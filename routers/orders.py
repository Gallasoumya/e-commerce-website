from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, selectinload

from app.catalog_models import Product
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.order_models import Order

router = APIRouter(prefix="/api/orders", tags=["orders"])

CANCELLABLE = {"pending", "paid"}


class RefundIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


def order_view(o: Order) -> dict:
    return {
        "id": o.id,
        "status": o.status,
        "total": str(o.total),
        "address": o.shipping_address,
        "refund_status": o.refund_status,
        "can_pay": o.status == "pending",
        "can_request_refund": o.status == "delivered" and o.refund_status is None,
        "items": [
            {"name": i.product_name, "quantity": i.quantity, "price": str(i.unit_price)}
            for i in o.items
        ],
    }


def lock_own_order(db: Session, order_id: int, user_id: int) -> Order:
    # the user_id filter means nobody can touch someone else's order
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
    )
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@router.get("")
def my_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    orders = db.scalars(
        select(Order)
        .where(Order.user_id == user.id)
        .options(selectinload(Order.items))
        .order_by(Order.id.desc())
    )
    return [order_view(o) for o in orders]


@router.get("/{order_id}")
def order_detail(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user.id)
        .options(selectinload(Order.items))
    )
    if not order:
        raise HTTPException(404, "Order not found")
    data = order_view(order)
    data["created_at"] = str(order.created_at)
    data["refund_reason"] = order.refund_reason
    data["items"] = [
        {
            "name": i.product_name,
            "quantity": i.quantity,
            "price": str(i.unit_price),
            "line_total": str(i.unit_price * i.quantity),
        }
        for i in order.items
    ]
    return data


@router.post("/{order_id}/cancel")
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user_id = user.id
    try:
        order = lock_own_order(db, order_id, user_id)
        if order.status not in CANCELLABLE:
            raise HTTPException(409, "This order can no longer be cancelled")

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

        if order.status == "paid":
            order.refund_status = "requested"
            order.refund_reason = "Cancelled by customer"
        order.status = "cancelled"
        db.commit()
    except OperationalError:
        db.rollback()
        raise HTTPException(409, "Store is busy, please try again")
    return {"message": "Order cancelled"}


@router.post("/{order_id}/refund")
def request_refund(
    order_id: int,
    payload: RefundIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = lock_own_order(db, order_id, user.id)
    if order.status != "delivered":
        raise HTTPException(409, "Refunds can only be requested for delivered orders")
    if order.refund_status is not None:
        raise HTTPException(409, "A refund was already requested for this order")
    order.refund_status = "requested"
    order.refund_reason = payload.reason.strip()
    db.commit()
    return {"message": "Refund request sent"}