import time

from app.models import Role
from app.services.password_reset import create_reset_token
from tests.helpers import PASSWORD, new_client


def test_register_login_and_me(client):
    reply = client.post(
        "/auth/register",
        json={"full_name": "Asha Rao", "email": "asha@example.com", "password": PASSWORD},
    )
    assert reply.status_code == 201
    assert "password" not in reply.text

    reply = client.post("/auth/login", json={"email": "asha@example.com", "password": PASSWORD})
    assert reply.status_code == 200
    assert client.get("/auth/me").json()["email"] == "asha@example.com"


def test_duplicate_email_is_refused(client, make_user):
    make_user("dup@example.com")
    reply = client.post(
        "/auth/register",
        json={"full_name": "Someone", "email": "dup@example.com", "password": PASSWORD},
    )
    assert reply.status_code == 409


def test_wrong_password_is_refused(client, make_user):
    make_user("a@example.com")
    reply = client.post("/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    assert reply.status_code == 401


def test_login_is_rate_limited(client, make_user):
    make_user("brute@example.com")
    codes = [
        client.post(
            "/auth/login", json={"email": "brute@example.com", "password": "bad-password"}
        ).status_code
        for _ in range(11)
    ]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


def test_anonymous_cannot_use_admin_api(client):
    assert client.get("/api/admin/orders").status_code == 401


def test_customer_cannot_use_admin_api(make_user):
    make_user("cust@example.com")
    customer = new_client("cust@example.com")
    assert customer.get("/api/admin/orders").status_code == 403
    assert customer.get("/api/admin/stats").status_code == 403


def test_admin_can_use_admin_api(make_user):
    make_user("boss@example.com", role=Role.ADMIN)
    admin = new_client("boss@example.com")
    assert admin.get("/api/admin/stats").status_code == 200


def test_password_reset_signs_out_old_sessions(db, client, make_user):
    make_user("reset@example.com")
    old_session = new_client("reset@example.com")
    assert old_session.get("/auth/me").status_code == 200

    time.sleep(1.2)  # session tokens are stamped to the second
    token = create_reset_token(db, "reset@example.com")
    assert token
    reply = client.post(
        "/auth/reset-password", json={"token": token, "password": "Another-pass-456"}
    )
    assert reply.status_code == 200

    assert old_session.get("/auth/me").status_code == 401
    reply = client.post(
        "/auth/login", json={"email": "reset@example.com", "password": "Another-pass-456"}
    )
    assert reply.status_code == 200