from pathlib import Path
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers import (
    admin_catalog,
    admin_orders,
    auth,
    cart,
    catalog,
    checkout,
    orders,
    pages,
    password,
    payments,
    policies,
    profile,
    reviews,
    shop_pages,
    wishlist,
)

app = FastAPI(title="E-Commerce Platform")

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # CSRF defence: a browser request that changes data must come from our own site.
    # Server-to-server calls (like the Razorpay webhook) send no Origin header.
    if request.method in WRITE_METHODS:
        origin = request.headers.get("origin")
        site = request.headers.get("sec-fetch-site")
        host = request.headers.get("host")
        if site == "cross-site" or (origin and urlparse(origin).netloc != host):
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


Path("uploads").mkdir(exist_ok=True)
app.mount("/media", StaticFiles(directory="uploads"), name="media")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

for module in (
    auth, pages, profile, password, admin_catalog, admin_orders,
    catalog, shop_pages, cart, wishlist, checkout, orders, reviews,
    policies, payments,
):
    app.include_router(module.router)

STATIC_PAGES = {
    "/cart": "cart.html",
    "/wishlist": "wishlist.html",
    "/orders": "orders.html",
    "/admin": "admin.html",
}


def make_page(filename: str):
    def view():
        return FileResponse(f"app/pages/{filename}")

    return view


for path, filename in STATIC_PAGES.items():
    app.add_api_route(path, make_page(filename), methods=["GET"], include_in_schema=False)


@app.get("/orders/{order_id}", include_in_schema=False)
def order_detail_page(order_id: int):
    return FileResponse("app/pages/order_detail.html")


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/shop")


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}