import hashlib
import hmac
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app

PASSWORD = "Str0ng-pass-123"
WEBHOOK_SECRET = "whsec_test_secret"
KEY_SECRET = "key_secret_test"
TOTAL_PAISE = 20000  # default test order: 2 items x Rs 100.00


def new_client(email: str, password: str = PASSWORD) -> TestClient:
    """A browser-like client that is logged in as this user."""
    client = TestClient(app)
    reply = client.post("/auth/login", json={"email": email, "password": password})
    assert reply.status_code == 200, reply.text
    return client


def webhook_body(razorpay_order_id, payment_id, amount, event="payment.captured") -> bytes:
    return json.dumps(
        {
            "event": event,
            "payload": {
                "payment": {
                    "entity": {
                        "id": payment_id,
                        "order_id": razorpay_order_id,
                        "amount": amount,
                        "status": "captured",
                    }
                }
            },
        }
    ).encode()


def send_webhook(client, body: bytes, event_id: str, secret: str = WEBHOOK_SECRET):
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/payments/webhook",
        content=body,
        headers={
            "X-Razorpay-Signature": signature,
            "X-Razorpay-Event-Id": event_id,
            "Content-Type": "application/json",
        },
    )


def checkout_signature(razorpay_order_id: str, payment_id: str) -> str:
    return hmac.new(
        KEY_SECRET.encode(), f"{razorpay_order_id}|{payment_id}".encode(), hashlib.sha256
    ).hexdigest()


# The helpers below end the open transaction first, so they always read fresh data.
def stock_of(db, product_id: int) -> int:
    db.rollback()
    return db.execute(
        text("SELECT stock FROM products WHERE id = :i"), {"i": product_id}
    ).scalar_one()


def order_row(db, order_id: int):
    db.rollback()
    return db.execute(
        text("SELECT status, razorpay_payment_id, refund_status FROM orders WHERE id = :i"),
        {"i": order_id},
    ).one()


def order_statuses(db) -> list[str]:
    db.rollback()
    return [r[0] for r in db.execute(text("SELECT status FROM orders ORDER BY id"))]


def place_pending_order(
    db, make_user, make_product, email="payer@example.com", price="100.00", qty=2, stock=10
):
    """Register a buyer, fill the cart, check out, and give the order a Razorpay id."""
    user_id, address_id = make_user(email)
    product_id = make_product(price=price, stock=stock)
    client = new_client(email)
    added = client.post("/api/cart/items", json={"product_id": product_id, "quantity": qty})
    assert added.status_code == 200, added.text
    checkout = client.post("/api/checkout", json={"address_id": address_id})
    assert checkout.status_code == 201, checkout.text
    order_id = checkout.json()["order_id"]
    rzp_id = f"order_RZP{order_id}"
    db.execute(
        text("UPDATE orders SET razorpay_order_id = :r WHERE id = :i"),
        {"r": rzp_id, "i": order_id},
    )
    db.commit()
    return SimpleNamespace(
        client=client, order_id=order_id, rzp_id=rzp_id,
        user_id=user_id, product_id=product_id, address_id=address_id,
    )