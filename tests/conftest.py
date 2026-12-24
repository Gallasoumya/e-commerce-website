import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.main import app  # importing the app also loads every model
from app.catalog_models import Category, Product
from app.config import settings
from app.database import Base, get_db
from app.models import Address, Role, User
from app.routers import auth as auth_router
from app.routers import password as password_router
from app.security import hash_password
from tests.helpers import KEY_SECRET, PASSWORD, WEBHOOK_SECRET

TEST_DB = "ecommerce_test"
real_url = make_url(settings.database_url)
assert real_url.database != TEST_DB, "Your real database must not be called ecommerce_test"

# make sure the test database exists
_admin = create_engine(real_url.set(database=None))
with _admin.begin() as conn:
    conn.execute(text(f"CREATE DATABASE IF NOT EXISTS {TEST_DB} CHARACTER SET utf8mb4"))
_admin.dispose()

engine = create_engine(
    real_url.set(database=TEST_DB), pool_size=15, max_overflow=15, pool_pre_ping=True
)
TestSession = sessionmaker(bind=engine)

Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)


def override_get_db():
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


app.dependency_overrides[get_db] = override_get_db

LIMITERS = (
    auth_router.login_by_account, auth_router.login_by_ip, auth_router.register_by_ip,
    password_router.forgot_by_ip, password_router.forgot_by_email, password_router.reset_by_ip,
)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Empty every table, reset limiters and settings before each test."""
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    for limiter in LIMITERS:
        limiter.hits.clear()
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_key")
    monkeypatch.setattr(settings, "razorpay_key_secret", KEY_SECRET)
    monkeypatch.setattr(settings, "razorpay_webhook_secret", WEBHOOK_SECRET)


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Catch emails instead of sending them. Each item is (to, subject, body)."""
    sent = []

    def fake_send(to, subject, body):
        sent.append((to, subject, body))

    monkeypatch.setattr("app.notifications.send_email", fake_send)
    monkeypatch.setattr("app.routers.password.send_email", fake_send)
    return sent


@pytest.fixture
def db():
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(db):
    def _make(email="buyer@example.com", role=Role.CUSTOMER, name="Test Buyer"):
        user = User(
            full_name=name, email=email, password_hash=hash_password(PASSWORD), role=role
        )
        db.add(user)
        db.flush()
        address = Address(
            user_id=user.id, line1="1 Test Street", city="Nellore",
            state="Andhra Pradesh", pincode="524001", phone="9999999999", is_default=True,
        )
        db.add(address)
        db.commit()
        return user.id, address.id

    return _make


@pytest.fixture
def make_product(db):
    def _make(name="Blue Shirt", price="100.00", stock=10, active=True):
        category = db.scalar(select(Category))
        if category is None:
            category = Category(name="Shirts", slug="shirts")
            db.add(category)
            db.flush()
        product = Product(
            category_id=category.id,
            name=name,
            slug=f"product-{uuid.uuid4().hex[:8]}",
            description="Test product",
            price=Decimal(price),
            stock=stock,
            is_active=active,
        )
        db.add(product)
        db.commit()
        return product.id

    return _make