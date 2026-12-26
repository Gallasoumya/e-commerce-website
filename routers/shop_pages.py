from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.catalog import get_product, list_categories, list_products

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "shop_templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

router = APIRouter(tags=["shop-pages"], include_in_schema=False)

PAGE_SIZE = 12
SORT_CHOICES = {
    "newest": "Newest",
    "price_asc": "Price: low to high",
    "price_desc": "Price: high to low",
    "name": "Name",
}


def parse_price(value: str) -> Decimal | None:
    """Turn form text into a safe price, or None if blank or invalid."""
    try:
        price = Decimal(value.strip())
        if price.is_finite() and price >= 0:
            return price
    except (InvalidOperation, ValueError):
        pass
    return None


@router.get("/shop", response_class=HTMLResponse)
def shop(
    request: Request,
    q: str = "",
    category: str = "",
    min_price: str = "",
    max_price: str = "",
    sort: str = "newest",
    page: int = 1,
    db: Session = Depends(get_db),
):
    if sort not in SORT_CHOICES:
        sort = "newest"
    page = max(page, 1)
    q = q.strip()[:100]
    category = category.strip()[:120]

    result = list_products(
        q=q or None,
        category=category or None,
        min_price=parse_price(min_price),
        max_price=parse_price(max_price),
        sort=sort,
        page=page,
        size=PAGE_SIZE,
        db=db,
    )
    total = result["total"]
    pages = max(1, -(-total // PAGE_SIZE))

    base_qs = urlencode(
        {
            k: v
            for k, v in {
                "q": q,
                "category": category,
                "min_price": min_price,
                "max_price": max_price,
                "sort": sort,
            }.items()
            if v
        }
    )
    return templates.TemplateResponse(
        request,
        "shop.html",
        {
            "items": result["items"],
            "total": total,
            "page": page,
            "pages": pages,
            "q": q,
            "category": category,
            "min_price": min_price,
            "max_price": max_price,
            "sort": sort,
            "sort_choices": SORT_CHOICES,
            "categories": list_categories(db=db),
            "base_qs": base_qs,
        },
    )


@router.get("/shop/{slug}", response_class=HTMLResponse)
def product_page(slug: str, request: Request, db: Session = Depends(get_db)):
    try:
        product = get_product(slug=slug, db=db)
    except HTTPException:
        return templates.TemplateResponse(request, "404.html", {}, status_code=404)
    return templates.TemplateResponse(request, "product.html", {"product": product})