from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import text

from tests.helpers import new_client, stock_of

BUYERS = 20
STOCK = 5


def test_last_items_are_never_oversold(db, make_user, make_product):
    product_id = make_product(stock=STOCK)

    buyers = []
    for n in range(BUYERS):
        email = f"buyer{n}@example.com"
        _, address_id = make_user(email)
        client = new_client(email)
        added = client.post("/api/cart/items", json={"product_id": product_id, "quantity": 1})
        assert added.status_code == 200
        buyers.append((client, address_id))

    def buy(pair):
        client, address_id = pair
        reply = client.post("/api/checkout", json={"address_id": address_id})
        detail = reply.json().get("detail", "") if reply.status_code != 201 else ""
        return reply.status_code, detail

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(buy, buyers))

    outcomes = Counter(results)
    print("\nOutcomes:", dict(outcomes))  # run with  pytest -s  to see this

    sold = sum(1 for code, _ in results if code == 201)
    left = stock_of(db, product_id)
    pending = db.execute(text("SELECT COUNT(*) FROM orders WHERE status = 'pending'")).scalar_one()

    assert all(code in (201, 409) for code, _ in results)
    assert sold >= 1
    assert sold <= STOCK, "more orders than items in stock"
    assert left >= 0, "stock went negative"
    assert left == STOCK - sold, "stock and orders do not match"
    assert pending == sold