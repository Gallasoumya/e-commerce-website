from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, selectinload

from app.catalog_models import Product
from app.database import get_db
from app.dependencies import require_admin
from app.models import User
from app.notifications import STATUS_MESSAGES, order_text, send_safely
from app.order_models import Order
from app.services.payments import refund_payment

router = APIRouter(
    prefix="/api/admin",
    tags=["admin-orders"],
    dependencies=[Depends(require_admin)],
)

# Admins cannot mark an order "paid": only a verified payment may do that.
NEXT = {
    "pending": {"cancelled"},
    "paid": {"packed", "cancelled"},
    "packed": {"shipped", "cancelled"},
    "shipped": {"delivered"},
}
STOCK_HELD = {"pending", "paid", "packed"}
REVENUE = ("paid", "packed", "shipped", "delivered")
LOW_STOCK = 5
PAGE = 20


class StatusIn(BaseModel):
    status: str


class RefundAction(BaseModel):
    action: str  # "approve" or "reject"


@router.get("/orders")
def list_orders(
    status: str | None = Query(None, max_length=20),
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Order, User.email)
        .join(User, User.id == Order.user_id)
        .options(selectinload(Order.items))
        .order_by(Order.id.desc())
        .offset((page - 1) * PAGE)
        .limit(PAGE)
    )
    if status:
        stmt = stmt.where(Order.status == status)
    return [
        {
            "id": o.id,
            "email": email,
            "status": o.status,
            "total": str(o.total),
            "address": o.shipping_address,
            "created_at": str(o.created_at),
            "refund_status": o.refund_status,
            "refund_reason": o.refund_reason,
            "allowed": sorted(NEXT.get(o.status, set())),
            "items": [
                {"name": i.product_name, "quantity": i.quantity, "price": str(i.unit_price)}
                for i in o.items
            ],
        }
        for o, email in db.execute(stmt).all()
    ]


@router.patch("/orders/{order_id}/status")
def set_status(
    order_id: int,
    payload: StatusIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
        if not order:
            raise HTTPException(404, "Order not found")
        if payload.status not in NEXT.get(order.status, set()):
            raise HTTPException(409, f"Cannot change {order.status} to {payload.status}")

        if payload.status == "cancelled" and order.status in STOCK_HELD:
            ids = sorted({i.product_id for i in order.items})
            products = {
                p.id: p
                for p in db.scalars(
                    select(Product)
                    .where(Product.id.in_(ids))
                    .order_by(Product.id)
                    .with_for_update()
                )
            }
            for item in order.items:
                products[item.product_id].stock += item.quantity  # give stock back

        if payload.status == "cancelled" and order.status in ("paid", "packed"):
            order.refund_status = "requested"  # the customer's money must go back
            order.refund_reason = "Cancelled by store"

        order.status = payload.status
        db.commit()
    except OperationalError:
        db.rollback()
        raise HTTPException(409, "Store is busy, please try again")

    customer = db.get(User, order.user_id)
    message = STATUS_MESSAGES.get(payload.status)
    if customer and message:
        background.add_task(
            send_safely,
            customer.email,
            f"Order #{order_id} update: {payload.status}",
            order_text(order, message),
        )
    return {"id": order_id, "status": payload.status}


@router.patch("/orders/{order_id}/refund")
def handle_refund(
    order_id: int,
    payload: RefundAction,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    if payload.action not in ("approve", "reject"):
        raise HTTPException(400, "Action must be approve or reject")
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if not order:
        raise HTTPException(404, "Order not found")
    if order.refund_status != "requested":
        raise HTTPException(409, "There is no refund request to handle")

    approved = payload.action == "approve"
    if approved and order.razorpay_payment_id:
        # real money goes back; if Razorpay refuses, nothing changes here
        refund_payment(order.razorpay_payment_id, order.total, order.id)

    order.refund_status = "refunded" if approved else "rejected"
    db.commit()

    customer = db.get(User, order.user_id)
    if customer:
        intro = (
            "Your refund has been approved."
            if approved
            else "We could not approve your refund request. Please contact us if you have questions."
        )
        background.add_task(
            send_safely,
            customer.email,
            f"Order #{order_id} refund {order.refund_status}",
            order_text(order, intro),
        )
    return {"id": order_id, "refund_status": order.refund_status}


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    by_status = dict(
        db.execute(select(Order.status, func.count(Order.id)).group_by(Order.status)).all()
    )
    revenue = db.scalar(
        select(func.coalesce(func.sum(Order.total), 0)).where(Order.status.in_(REVENUE))
    )
    low = db.scalars(
        select(Product)
        .where(Product.is_active.is_(True), Product.stock <= LOW_STOCK)
        .order_by(Product.stock, Product.id)
        .limit(20)
    ).all()
    return {
        "orders_by_status": by_status,
        "revenue": str(revenue),
        "low_stock": [{"id": p.id, "name": p.name, "stock": p.stock} for p in low],
    }