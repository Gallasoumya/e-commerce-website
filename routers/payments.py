import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.notifications import send_safely
from app.order_models import Order
from app.payment_models import WebhookEvent
from app.services.payments import (
    confirm_with_razorpay,
    get_client,
    mark_order_paid,
    to_paise,
    verify_checkout_signature,
    verify_webhook_signature,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/payments", tags=["payments"])

HANDLED_EVENTS = {"payment.captured", "order.paid"}


class CreateIn(BaseModel):
    order_id: int


class VerifyIn(BaseModel):
    razorpay_order_id: str = Field(max_length=64)
    razorpay_payment_id: str = Field(max_length=64)
    razorpay_signature: str = Field(max_length=200)


def queue_email(background: BackgroundTasks, outcome: dict) -> None:
    if outcome.get("email"):
        background.add_task(send_safely, outcome["email"], outcome["subject"], outcome["text"])


@router.post("/create")
def create_payment(
    payload: CreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user_id, name, email = user.id, user.full_name, user.email
    order = db.scalar(
        select(Order)
        .where(Order.id == payload.order_id, Order.user_id == user_id)
        .with_for_update()
    )
    if not order:
        raise HTTPException(404, "Order not found")
    if order.status != "pending":
        raise HTTPException(409, "This order is not waiting for payment")

    amount = to_paise(order.total)  # the amount always comes from OUR database
    if not order.razorpay_order_id:
        client = get_client()
        try:
            created = client.order.create(
                {
                    "amount": amount,
                    "currency": "INR",
                    "receipt": f"order_{order.id}",
                    "notes": {"order_id": str(order.id)},
                }
            )
        except Exception:
            log.exception("Could not create Razorpay order")
            raise HTTPException(502, "Payment service is not reachable right now")
        order.razorpay_order_id = created["id"]
        db.commit()

    return {
        "key_id": settings.razorpay_key_id,
        "razorpay_order_id": order.razorpay_order_id,
        "amount": amount,
        "currency": "INR",
        "order_id": order.id,
        "name": name,
        "email": email,
    }


@router.post("/verify")
def verify_payment(
    payload: VerifyIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not settings.razorpay_key_secret:
        raise HTTPException(503, "Payments are not set up yet")

    if not verify_checkout_signature(
        payload.razorpay_order_id, payload.razorpay_payment_id, payload.razorpay_signature
    ):
        raise HTTPException(400, "Payment could not be verified")

    mine = db.scalar(
        select(Order.id).where(
            Order.razorpay_order_id == payload.razorpay_order_id,
            Order.user_id == user.id,
        )
    )
    if not mine:
        raise HTTPException(404, "Order not found")

    try:
        amount = confirm_with_razorpay(
            get_client(), payload.razorpay_order_id, payload.razorpay_payment_id
        )
    except HTTPException:
        raise
    except Exception:
        log.exception("Could not confirm payment with Razorpay")
        raise HTTPException(
            502,
            "We could not confirm the payment yet. If money was taken, your order "
            "will be updated automatically within a few minutes.",
        )

    outcome = mark_order_paid(
        db, payload.razorpay_order_id, payload.razorpay_payment_id, amount
    )
    db.commit()
    queue_email(background, outcome)
    return {"result": outcome["result"], "order_id": mine}


def process_webhook(db: Session, event: str, event_id: str | None, payload: dict) -> dict:
    try:
        entity = payload["payload"]["payment"]["entity"]
        payment_id = entity["id"]
        amount = int(entity["amount"])
        razorpay_order_id = entity.get("order_id")
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Unexpected webhook content")

    # the event row and the order update share one transaction:
    # if anything fails, both roll back and Razorpay retries
    if event_id:
        db.add(WebhookEvent(event_id=event_id[:100], event_type=event))
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            return {"result": "duplicate"}

    outcome = mark_order_paid(db, razorpay_order_id, payment_id, amount)
    db.commit()
    return outcome


@router.post("/webhook")
async def webhook(
    request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
):
    secret = settings.razorpay_webhook_secret
    if not secret:
        raise HTTPException(503, "Webhook is not set up")

    body = await request.body()
    signature = request.headers.get("x-razorpay-signature", "")
    if not verify_webhook_signature(body, signature, secret):
        raise HTTPException(400, "Invalid signature")

    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(400, "Invalid JSON")

    event = payload.get("event")
    if event not in HANDLED_EVENTS:
        return {"result": "ignored"}

    outcome = await run_in_threadpool(
        process_webhook, db, event, request.headers.get("x-razorpay-event-id"), payload
    )
    queue_email(background, outcome)
    return {"result": outcome["result"]}