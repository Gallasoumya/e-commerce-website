from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.cart_models import CartItem
from app.catalog_models import Category, Product
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Address, User
from app.notifications import order_text, send_safely
from app.order_models import Order, OrderItem

router = APIRouter(prefix="/api/checkout", tags=["checkout"])

HOLD_MINUTES = 30


class CheckoutIn(BaseModel):
    address_id: int


class CheckoutOut(BaseModel):
    order_id: int
    status: str
    total: Decimal


@router.get("/addresses")
def my_addresses(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    rows = db.scalars(select(Address).where(Address.user_id == user.id))
    return [
        {"id": a.id, "label": f"{a.line1}, {a.city} - {a.pincode}"} for a in rows
    ]


def place_order(db: Session, user_id: int, address_id: int) -> Order:
    # Lock this user, so a double-click waits its turn
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())

    address = db.scalar(
        select(Address).where(Address.id == address_id, Address.user_id == user_id)
    )
    if not address:
        raise HTTPException(404, "Address not found")

    cart = db.scalars(
        select(CartItem).where(CartItem.user_id == user_id).with_for_update()
    ).all()
    if not cart:
        raise HTTPException(400, "Your cart is empty")

    # This user's old unpaid order, plus anyone's expired ones
    cutoff = db.scalar(select(func.now())) - timedelta(minutes=HOLD_MINUTES)
    stale = db.scalars(
        select(Order)
        .where(
            Order.status == "pending",
            or_(Order.user_id == user_id, Order.created_at < cutoff),
        )
        .with_for_update()
    ).all()

    # Lock all affected products, always in id order, to avoid deadlocks
    ids = {c.product_id for c in cart}
    ids |= {i.product_id for o in stale for i in o.items}
    products = {
        p.id: p
        for p in db.scalars(
            select(Product)
            .where(Product.id.in_(ids))
            .order_by(Product.id)
            .with_for_update()
        )
    }

    # Give reserved stock back
    for old in stale:
        old.status = "cancelled"
        for item in old.items:
            products[item.product_id].stock += item.quantity

    active_categories = set(
        db.scalars(select(Category.id).where(Category.is_active.is_(True)))
    )

    order = Order(
        user_id=user_id,
        status="pending",
        total=Decimal("0.00"),
        shipping_address=", ".join(
            filter(None, [
                user.full_name, address.line1, address.line2, address.city,
                address.state, address.pincode, address.phone,
            ])
        ),
    )

    for line in cart:
        p = products[line.product_id]
        if not p.is_active or p.category_id not in active_categories:
            raise HTTPException(409, f"{p.name} is no longer available")
        if p.stock < line.quantity:
            raise HTTPException(409, f"Only {p.stock} left of {p.name}")

        p.stock -= line.quantity  # reserve
        order.total += p.price * line.quantity
        order.items.append(
            OrderItem(
                product_id=p.id,
                product_name=p.name,
                unit_price=p.price,
                quantity=line.quantity,
            )
        )

    db.add(order)
    return order


@router.post("", response_model=CheckoutOut, status_code=201)
def checkout(
    payload: CheckoutIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user_id, email = user.id, user.email
    db.commit()  # start a fresh transaction
    try:
        order = place_order(db, user_id, payload.address_id)
        db.commit()
    except OperationalError:
        db.rollback()
        raise HTTPException(409, "Store is busy, please try again")

    background.add_task(
        send_safely,
        email,
        f"We received your order #{order.id}",
        order_text(order, "Thank you for shopping with us. Your order is waiting for payment."),
    )
    return CheckoutOut(order_id=order.id, status=order.status, total=order.total)