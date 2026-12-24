from sqlalchemy import text

from app.models import Role
from tests.helpers import (
    TOTAL_PAISE, new_client, place_pending_order, send_webhook, stock_of, webhook_body,
)


def test_customers_cannot_touch_each_others_orders(db, make_user, make_product):
    o = place_pending_order(db, make_user, make_product)
    make_user("snoop@example.com")
    snoop = new_client("snoop@example.com")

    assert snoop.get(f"/api/orders/{o.order_id}").status_code == 404
    assert snoop.post(f"/api/orders/{o.order_id}/cancel").status_code == 404
    assert snoop.post(f"/api/orders/{o.order_id}/refund", json={"reason": "not mine"}).status_code == 404
    assert o.client.get(f"/api/orders/{o.order_id}").status_code == 200


def test_cancelling_a_paid_order_returns_stock_and_flags_a_refund(db, make_user, make_product):
    o = place_pending_order(db, make_user, make_product, stock=10)
    send_webhook(o.client, webhook_body(o.rzp_id, "pay_A1", TOTAL_PAISE), "evt_1")
    assert stock_of(db, o.product_id) == 8

    assert o.client.post(f"/api/orders/{o.order_id}/cancel").status_code == 200
    assert stock_of(db, o.product_id) == 10
    row = db.execute(
        text("SELECT status, refund_status FROM orders WHERE id = :i"), {"i": o.order_id}
    ).one()
    assert (row.status, row.refund_status) == ("cancelled", "requested")


def test_only_buyers_of_delivered_orders_can_review(db, make_user, make_product):
    o = place_pending_order(db, make_user, make_product)
    url = f"/api/products/{o.product_id}/reviews"
    review = {"rating": 5, "comment": "Great"}

    assert o.client.post(url, json=review).status_code == 403  # nothing delivered yet

    send_webhook(o.client, webhook_body(o.rzp_id, "pay_A1", TOTAL_PAISE), "evt_1")
    db.execute(text("UPDATE orders SET status = 'delivered' WHERE id = :i"), {"i": o.order_id})
    db.commit()

    assert o.client.post(url, json=review).status_code == 201
    assert o.client.post(url, json=review).status_code == 409  # only one review each

    make_user("stranger@example.com")
    assert new_client("stranger@example.com").post(url, json=review).status_code == 403


def test_cross_site_writes_are_blocked(client):
    evil = client.post("/auth/logout", headers={"Origin": "http://evil.example"})
    assert evil.status_code == 403
    assert client.post("/auth/logout").status_code == 204


def test_security_headers_are_present(client):
    headers = client.get("/shop").headers
    assert headers["x-frame-options"] == "DENY"
    assert headers["x-content-type-options"] == "nosniff"


def test_sql_injection_text_is_harmless(client, make_product):
    make_product(name="Blue Shirt")
    for attack in ("' OR '1'='1", "'; DROP TABLE products; --"):
        reply = client.get("/shop", params={"q": attack})
        assert reply.status_code == 200
        assert "Blue Shirt" not in reply.text
    assert "Blue Shirt" in client.get("/shop", params={"q": "Blue"}).text  # tables still there


def test_script_in_a_product_name_is_escaped(client, make_product):
    make_product(name="<script>alert(1)</script>")
    page = client.get("/shop").text
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_a_fake_image_upload_is_refused(make_user, make_product):
    make_user("boss@example.com", role=Role.ADMIN)
    product_id = make_product()
    admin = new_client("boss@example.com")
    reply = admin.post(
        f"/api/admin/products/{product_id}/images",
        files={"file": ("virus.jpg", b"this is not an image", "image/jpeg")},
    )
    assert 400 <= reply.status_code < 500
    