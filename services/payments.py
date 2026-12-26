import hashlib
import hmac
import logging
from decimal import Decimal

import razorpay
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.cart_models import CartItem
from app.config import settings
from app.models import User
from app.notifications import order_text
from app.order_models import Order

log = logging.getLogger(__name__)


def get_client() -> razorpay.Client:
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise HTTPException(503, "Payments are not set up yet")
    return razorpay.Client(
        auth=(settings.razorpay_key_id, settings.razorpay_key_secret)
    )


def to_paise(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def verify_checkout_signature(order_id: str, payment_id: str, signature: str) -> bool:
    """Razorpay signs 'order_id|payment_id' with our key secret."""
    expected = hmac.new(
        settings.razorpay_key_secret.encode(),
        f"{order_id}|{payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return _same(expected, signature)


def verify_webhook_signature(body: bytes, signature: str, secret: str) -> bool:
    """Razorpay signs the raw webhook body with our webhook secret."""
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return _same(expected, signature)


def confirm_with_razorpay(client, razorpay_order_id: str, payment_id: str) -> int:
    """Ask Razorpay itself what happened. Returns the paid amount in paise."""
    payment = client.payment.fetch(payment_id)
    if payment.get("order_id") != razorpay_order_id:
        raise HTTPException(400, "Payment does not match this order")
    status = payment.get("status")
    if status == "authorized":  # not captured yet, so capture it now
        payment = client.payment.capture(payment_id, payment["amount"], {"currency": "INR"})
        status = payment.get("status")
    if status != "captured":
        raise HTTPException(402, "Payment was not completed")
    return int(payment["amount"])


def mark_order_paid(
    db: Session, razorpay_order_id: str | None, payment_id: str, amount_paise: int
) -> dict:
    """Safe to call many times. The caller commits. Returns what happened."""
    if not razorpay_order_id:  # never match an order by a missing id
        return {"result": "unknown"}

    order = db.scalar(
        select(Order).where(Order.razorpay_order_id == razorpay_order_id).with_for_update()
    )
    if order is None:
        log.error("Payment %s is for an unknown Razorpay order", payment_id)
        return {"result": "unknown"}
    if order.razorpay_payment_id == payment_id:
        return {"result": "already", "order_id": order.id}
    if amount_paise != to_paise(order.total):
        log.error("Payment %s amount %s does not match order %s", payment_id, amount_paise, order.id)
        return {"result": "mismatch", "order_id": order.id}

    customer = db.get(User, order.user_id)
    email = customer.email if customer else None

    if order.status == "pending":
        order.status = "paid"
        order.razorpay_payment_id = payment_id
        product_ids = [i.product_id for i in order.items]
        db.execute(
            delete(CartItem).where(
                CartItem.user_id == order.user_id, CartItem.product_id.in_(product_ids)
            )
        )
        return {
            "result": "paid",
            "order_id": order.id,
            "email": email,
            "subject": f"Payment received for order #{order.id}",
            "text": order_text(order, "We received your payment. Thank you! We will pack your order soon."),
        }

    if order.status == "cancelled" and order.razorpay_payment_id is None:
        # the money arrived after the order was cancelled or expired
        order.razorpay_payment_id = payment_id
        order.refund_status = "requested"
        order.refund_reason = "Payment received after the order expired"
        return {
            "result": "late",
            "order_id": order.id,
            "email": email,
            "subject": f"Order #{order.id} could not be completed",
            "text": order_text(
                order,
                "Your payment reached us after this order had expired, so we could not keep your items. "
                "A refund has been requested and will be processed.",
            ),
        }

    log.warning("Payment %s ignored: order %s is %s", payment_id, order.id, order.status)
    return {"result": "ignored", "order_id": order.id}


def refund_payment(payment_id: str, amount: Decimal, order_id: int) -> None:
    client = get_client()
    try:
        client.payment.refund(
            payment_id,
            {"amount": to_paise(amount), "speed": "normal", "notes": {"order_id": str(order_id)}},
        )
    except Exception as exc:
        log.exception("Razorpay refund failed for order %s", order_id)
        raise HTTPException(502, f"Razorpay could not refund this payment: {str(exc)[:200]}")