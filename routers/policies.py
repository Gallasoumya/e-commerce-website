from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "shop_templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

router = APIRouter(tags=["policies"], include_in_schema=False)

# ---- EDIT THESE FOUR ----
STORE_NAME = "My Store"
SUPPORT_EMAIL = "support@example.com"
STORE_ADDRESS = "[Your full address, city, state, PIN code]"
GRIEVANCE_OFFICER = "[Your name]"
# -------------------------

UPDATED = "December 2026"

PAGES = {
    "contact": (
        "Contact us",
        [
            ("Customer support",
             f"Email us at {SUPPORT_EMAIL}. We reply within 2 working days. "
             "Please include your order number if your question is about an order."),
            ("Seller details",
             f"{STORE_NAME}\n{STORE_ADDRESS}"),
            ("Grievance officer",
             f"Name: {GRIEVANCE_OFFICER}\nEmail: {SUPPORT_EMAIL}\n"
             "If you have a complaint, write to us and we will acknowledge it within 48 hours "
             "and aim to resolve it within one month."),
        ],
    ),
    "terms": (
        "Terms and conditions",
        [
            ("Using this website",
             f"By using the {STORE_NAME} website and placing an order you agree to these terms. "
             "You must give correct details and keep your password private."),
            ("Orders and prices",
             "All prices are in Indian rupees (INR). An order is confirmed once payment is received. "
             "We may cancel an order if an item is out of stock or a price was shown by mistake, "
             "and we will refund any payment already made."),
            ("Your account",
             "You are responsible for activity on your account. Tell us at once if you think "
             "someone else has used it."),
            ("Limits of liability",
             "We take care to describe products accurately, but colours may differ slightly "
             "on different screens. Our liability for any order is limited to the amount you paid for it."),
            ("Governing law",
             "These terms are governed by the laws of India. Disputes are subject to the courts "
             "at our registered business location."),
        ],
    ),
    "privacy": (
        "Privacy policy",
        [
            ("What we collect",
             "Your name, email address, delivery addresses, phone number, order history "
             "and the products you add to your cart or wishlist."),
            ("How we use it",
             "To process and deliver orders, send order emails, give support, and keep the website secure."),
            ("Payments",
             "Payments are handled by our payment partner. We never see or store your card, "
             "UPI or net banking details."),
            ("Who we share it with",
             "Only with services needed to fulfil your order: the payment partner, the courier, "
             "and our email provider. We do not sell your personal data."),
            ("Cookies",
             "We use a secure cookie to keep you logged in. We do not use advertising cookies."),
            ("Your choices",
             f"You can see and change your details on your account page. To delete your account "
             f"or ask a question about your data, email {SUPPORT_EMAIL}."),
            ("Security",
             "Passwords are stored in hashed form, and the website uses encrypted connections."),
        ],
    ),
    "refunds": (
        "Cancellation and refund policy",
        [
            ("Cancelling an order",
             "You can cancel an order from My Orders until it has been packed. "
             "If you had already paid, your refund is raised automatically."),
            ("Returns and refunds",
             "If your delivered order has a problem, request a refund from My Orders within "
             "[7 days] of delivery and tell us what is wrong. We review every request."),
            ("How refunds are paid",
             "Approved refunds go back to your original payment method within "
             "[5 to 7 working days]."),
            ("Items we cannot refund",
             "[List any items that cannot be returned, for example used or personalised items.]"),
        ],
    ),
    "shipping": (
        "Shipping policy",
        [
            ("Where we deliver",
             "We deliver across India to the address you choose at checkout."),
            ("Delivery time",
             "Orders are packed within [1 to 2 working days] and usually arrive within "
             "[3 to 7 working days], depending on your location."),
            ("Shipping charges",
             "[State your shipping charge, or say shipping is free.]"),
            ("Tracking",
             "We email you when your order is shipped and again when it is delivered. "
             "You can also follow progress under My Orders."),
        ],
    ),
}


@router.get("/policies/{slug}", response_class=HTMLResponse)
def policy_page(slug: str, request: Request):
    page = PAGES.get(slug)
    if page is None:
        return templates.TemplateResponse(request, "404.html", {}, status_code=404)
    title, sections = page
    return templates.TemplateResponse(
        request,
        "policy.html",
        {"title": title, "sections": sections, "updated": UPDATED},
    )