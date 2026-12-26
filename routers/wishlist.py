from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.catalog_models import Category, Product
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.routers.cart import get_active_product
from app.wishlist_models import WishlistItem

router = APIRouter(prefix="/api/wishlist", tags=["wishlist"])


class WishlistLine(BaseModel):
    product_id: int
    name: str
    slug: str
    image: str | None
    price: Decimal
    in_stock: bool


def build_wishlist(db: Session, user: User) -> list[WishlistLine]:
    products = db.scalars(
        select(Product)
        .join(WishlistItem, WishlistItem.product_id == Product.id)
        .join(Category, Product.category_id == Category.id)
        .where(
            WishlistItem.user_id == user.id,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
        .options(selectinload(Product.images))
        .order_by(WishlistItem.id.desc())
    ).all()
    return [
        WishlistLine(
            product_id=p.id,
            name=p.name,
            slug=p.slug,
            image=p.images[0].file_path if p.images else None,
            price=p.price,
            in_stock=p.stock > 0,
        )
        for p in products
    ]


@router.get("", response_model=list[WishlistLine])
def view_wishlist(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return build_wishlist(db, user)


@router.post("/items/{product_id}", response_model=list[WishlistLine])
def add_to_wishlist(
    product_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    product = get_active_product(db, product_id)
    db.add(WishlistItem(user_id=user.id, product_id=product.id))
    try:
        db.commit()
    except IntegrityError:  # already saved
        db.rollback()
    return build_wishlist(db, user)


@router.delete("/items/{product_id}", response_model=list[WishlistLine])
def remove_from_wishlist(
    product_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = db.scalar(
        select(WishlistItem).where(
            WishlistItem.user_id == user.id,
            WishlistItem.product_id == product_id,
        )
    )
    if item:
        db.delete(item)
        db.commit()
    return build_wishlist(db, user)