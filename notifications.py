import logging

from app.mailer import send_email

log = logging.getLogger(__name__)

STATUS_MESSAGES = {
    "packed": "Your order has been packed and will be shipped soon.",
    "shipped": "Your order has been shipped and is on its way.",
    "delivered": "Your order has been delivered. You can now review the products on our website.",
    "cancelled": "Your order has been cancelled.",
}


def order_text(order, intro: str) -> str:
    # build the text while the database session is still open
    lines = [intro, "", f"Order #{order.id}", ""]
    for item in order.items:
        lines.append(f"- {item.product_name} x {item.quantity} (Rs. {item.unit_price} each)")
    lines += ["", f"Total: Rs. {order.total}", "", "Delivery address:", order.shipping_address]
    return "\n".join(lines)


def send_safely(to: str, subject: str, body: str) -> None:
    # an email problem must never break an order
    try:
        send_email(to, subject, body)
    except Exception:
        log.exception("Order email could not be sent")