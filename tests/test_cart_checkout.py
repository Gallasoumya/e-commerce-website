from decimal import Decimal

from sqlalchemy import update

from app.catalog_models import Product
from tests.helpers import new_client, order_statuses, stock_of


def add(client, product_id, qty=1):
    return client.post("/api/cart/items", json={"product_id": product_id, "quantity": qty})


def test_cannot_add_more_than_stock(make_user, make_product):
    make_user("a@example.com")
    product_id = make_product(stock=3)
    assert add(new_client("a@example.com"), product_id, 5).status_code == 409


def test_cart_total_uses_the_database_price(db, make_user, make_product):
    make_user("a@example.com")
    product_id = make_product(price="100.00")
    client = new_client("a@example.com")
    add(client, product_id, 2)
    assert Decimal(str(client.get("/api/cart").json()["subtotal"])) == Decimal("200.00")

    db.execute(update(Product).where(Product.id == product_id).values(price=Decimal("150.00")))
    db.commit()
    assert Decimal(str(client.get("/api/cart").json()["subtotal"])) == Decimal("300.00")


def test_checkout_reserves_stock_and_prices_from_the_database(db, make_user, make_product):
    _, address_id = make_user("a@example.com")
    product_id = make_product(price="100.00", stock=10)
    client = new_client("a@example.com")
    add(client, product_id, 3)

    reply = client.post("/api/checkout", json={"address_id": address_id})
    assert reply.status_code == 201
    assert reply.json()["status"] == "pending"
    assert Decimal(str(reply.json()["total"])) == Decimal("300.00")
    assert stock_of(db, product_id) == 7


def test_checking_out_twice_keeps_one_pending_order(db, make_user, make_product):
    _, address_id = make_user("a@example.com")
    product_id = make_product(stock=10)
    client = new_client("a@example.com")
    add(client, product_id, 3)

    assert client.post("/api/checkout", json={"address_id": address_id}).status_code == 201
    assert client.post("/api/checkout", json={"address_id": address_id}).status_code == 201

    assert order_statuses(db) == ["cancelled", "pending"]
    assert stock_of(db, product_id) == 7  # reserved once, not twice


def test_empty_cart_cannot_check_out(make_user):
    _, address_id = make_user("a@example.com")
    reply = new_client("a@example.com").post("/api/checkout", json={"address_id": address_id})
    assert reply.status_code == 400


def test_cannot_check_out_to_someone_elses_address(make_user, make_product):
    _, other_address = make_user("owner@example.com")
    make_user("thief@example.com")
    product_id = make_product()
    thief = new_client("thief@example.com")
    add(thief, product_id)
    assert thief.post("/api/checkout", json={"address_id": other_address}).status_code == 404


def test_hidden_product_cannot_be_bought(db, make_user, make_product):
    _, address_id = make_user("a@example.com")
    product_id = make_product()
    client = new_client("a@example.com")
    add(client, product_id)

    db.execute(update(Product).where(Product.id == product_id).values(is_active=False))
    db.commit()
    assert client.post("/api/checkout", json={"address_id": address_id}).status_code == 409