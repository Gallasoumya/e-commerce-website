from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.catalog_models import Category, Product
from app.catalog_schemas import CategoryOut, ProductPage, ProductPublic
from app.database import get_db

router = APIRouter(prefix="/api", tags=["catalog"])

# Whitelist of sort options. The id is the tie-breaker so pages stay stable.
SORTS = {
    "newest": (Product.id.desc(),),
    "price_asc": (Product.price.asc(), Product.id.asc()),
    "price_desc": (Product.price.desc(), Product.id.asc()),
    "name": (Product.name.asc(), Product.id.asc()),
}


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    stmt = select(Category).where(Category.is_active.is_(True)).order_by(Category.name)
    return db.scalars(stmt).all()


@router.get("/products", response_model=ProductPage)
def list_products(
    q: str | None = Query(None, max_length=100),
    category: str | None = Query(None, max_length=120),  # category slug
    min_price: Decimal | None = Query(None, ge=0),
    max_price: Decimal | None = Query(None, ge=0),
    sort: Literal["newest", "price_asc", "price_desc", "name"] = "newest",
    page: int = Query(1, ge=1),
    size: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    filters = [Product.is_active.is_(True), Category.is_active.is_(True)]
    if category:
        filters.append(Category.slug == category)
    if min_price is not None:
        filters.append(Product.price >= min_price)
    if max_price is not None:
        filters.append(Product.price <= max_price)
    if q and q.strip():
        term = q.strip()
        filters.append(
            or_(
                Product.name.contains(term, autoescape=True),
                Product.description.contains(term, autoescape=True),
            )
        )

    join_on = Product.category_id == Category.id

    total = db.scalar(
        select(func.count(Product.id)).join(Category, join_on).where(*filters)
    )
    items = db.scalars(
        select(Product)
        .join(Category, join_on)
        .where(*filters)
        .options(selectinload(Product.images))  # one extra query, not one per product
        .order_by(*SORTS[sort])
        .offset((page - 1) * size)
        .limit(size)
    ).all()

    return {"items": items, "total": total or 0, "page": page, "size": size}


@router.get("/products/{slug}", response_model=ProductPublic)
def get_product(slug: str, db: Session = Depends(get_db)):
    product = db.scalar(
        select(Product)
        .join(Category, Product.category_id == Category.id)
        .where(
            Product.slug == slug,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
        .options(selectinload(Product.images))
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
