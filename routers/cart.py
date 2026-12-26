from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.cart_models import CartItem
from app.cart_schemas import CartAdd, CartLine, CartOut, CartUpdate
from app.catalog_models import Category, Product
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User

router = APIRouter(prefix="/api/cart", tags=["cart"])

MAX_QTY = 10


def get_active_product(db: Session, product_id: int) -> Product:
    product = db.scalar(
        select(Product)
        .join(Category, Product.category_id == Category.id)
        .where(
            Product.id == product_id,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def build_cart(db: Session, user: User) -> CartOut:
    rows = db.scalars(
        select(CartItem)
        .where(CartItem.user_id == user.id)
        .options(selectinload(CartItem.product).selectinload(Product.images))
        .order_by(CartItem.id)
    ).all()

    # categories that are currently switched on
    active_ids = set(
        db.scalars(select(Category.id).where(Category.is_active.is_(True))).all()
    )

    lines: list[CartLine] = []
    subtotal = Decimal("0.00")
    count = 0
    for row in rows:
        p = row.product
        available = (
            p.is_active and p.category_id in active_ids and p.stock >= row.quantity
        )
        line_total = p.price * row.quantity  # price always read from products
        if available:  # unavailable lines are shown but not charged
            subtotal += line_total
            count += row.quantity
        lines.append(
            CartLine(
                product_id=p.id,
                name=p.name,
                slug=p.slug,
                image=p.images[0].file_path if p.images else None,
                unit_price=p.price,
                quantity=row.quantity,
                line_total=line_total,
                stock=p.stock,
                available=available,
            )
        )
    return CartOut(items=lines, item_count=count, subtotal=subtotal)


@router.get("", response_model=CartOut)
def view_cart(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return build_cart(db, user)


@router.post("/items", response_model=CartOut)
def add_to_cart(
    payload: CartAdd,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    product = get_active_product(db, payload.product_id)
    item = db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id, CartItem.product_id == product.id
        )
    )
    new_qty = (item.quantity if item else 0) + payload.quantity
    if new_qty > MAX_QTY:
        raise HTTPException(
            status_code=400, detail=f"Maximum {MAX_QTY} per product"
        )
    if new_qty > product.stock:
        raise HTTPException(
            status_code=409, detail=f"Only {product.stock} in stock"
        )

    if item:
        item.quantity = new_qty
    else:
        db.add(CartItem(user_id=user.id, product_id=product.id, quantity=new_qty))
    try:
        db.commit()
    except IntegrityError:  # double-click race hit the unique constraint
        db.rollback()
        raise HTTPException(status_code=409, detail="Please try again")
    return build_cart(db, user)


@router.patch("/items/{product_id}", response_model=CartOut)
def update_cart_item(
    product_id: int,
    payload: CartUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id, CartItem.product_id == product_id
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not in cart")
    product = get_active_product(db, product_id)
    if payload.quantity > product.stock:
        raise HTTPException(
            status_code=409, detail=f"Only {product.stock} in stock"
        )
    item.quantity = payload.quantity
    db.commit()
    return build_cart(db, user)


@router.delete("/items/{product_id}", response_model=CartOut)
def remove_cart_item(
    product_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id, CartItem.product_id == product_id
        )
    )
    if item:
        db.delete(item)
        db.commit()
    return build_cart(db, user)