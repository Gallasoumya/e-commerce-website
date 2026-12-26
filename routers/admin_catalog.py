import re

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.catalog_models import Category, Product, ProductImage
from app.catalog_schemas import (
    CategoryCreate,
    CategoryOut,
    ImageOut,
    ProductAdminOut,
    ProductCreate,
    ProductOut,
    ProductUpdate,
)
from app.database import get_db
from app.dependencies import require_admin
from app.services.images import delete_image_file, save_product_image

router = APIRouter(
    prefix="/api/admin",
    tags=["admin-catalog"],
    dependencies=[Depends(require_admin)],  # every route here is admin-only
)

MAX_IMAGES_PER_PRODUCT = 8


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "item"


def unique_slug(db: Session, model, base: str) -> str:
    slug, n = base, 2
    while db.scalar(select(model.id).where(model.slug == slug)):
        slug = f"{base}-{n}"
        n += 1
    return slug


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    name = payload.name.strip()
    category = Category(name=name, slug=unique_slug(db, Category, slugify(name)))
    db.add(category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category already exists")
    db.refresh(category)
    return category


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int, payload: CategoryUpdate, db: Session = Depends(get_db)
):
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    data = payload.model_dump(exclude_none=True)
    if "name" in data:
        category.name = data["name"].strip()  # the slug stays the same
    if "is_active" in data:
        category.is_active = data["is_active"]
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category name already exists")
    db.refresh(category)
    return category


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    if not db.get(Category, payload.category_id):
        raise HTTPException(status_code=404, detail="Category not found")
    name = payload.name.strip()
    product = Product(
        category_id=payload.category_id,
        name=name,
        slug=unique_slug(db, Product, slugify(name)),
        description=payload.description,
        price=payload.price,
        stock=payload.stock,
    )
    db.add(product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Could not create product, try again"
        )
    db.refresh(product)
    return product


@router.get("/products", response_model=list[ProductAdminOut])
def list_products(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Product)
        .options(selectinload(Product.images))
        .order_by(Product.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return db.scalars(stmt).all()


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    data = payload.model_dump(exclude_none=True)
    if "category_id" in data and not db.get(Category, data["category_id"]):
        raise HTTPException(status_code=404, detail="Category not found")
    for field, value in data.items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/products/{product_id}", status_code=204)
def deactivate_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    product.is_active = False  # soft delete: old orders keep pointing at it
    db.commit()


@router.post("/products/{product_id}/images", response_model=ImageOut, status_code=201)
def upload_product_image(
    product_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if len(product.images) >= MAX_IMAGES_PER_PRODUCT:
        raise HTTPException(status_code=400, detail="Image limit reached (8)")

    path = save_product_image(file)
    image = ProductImage(
        product_id=product_id, file_path=path, position=len(product.images)
    )
    db.add(image)
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_image_file(path)  # don't leave an orphan file behind
        raise
    db.refresh(image)
    return image


@router.delete("/images/{image_id}", status_code=204)
def delete_product_image(image_id: int, db: Session = Depends(get_db)):
    image = db.get(ProductImage, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    path = image.file_path
    db.delete(image)
    db.commit()
    delete_image_file(path)