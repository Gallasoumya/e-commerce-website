from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.catalog_models import Product
from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models import User
from app.order_models import Order, OrderItem
from app.review_models import Review

router = APIRouter(tags=["reviews"])


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class VisibleIn(BaseModel):
    is_visible: bool


@router.get("/api/products/{product_id}/reviews")
def list_reviews(product_id: int, db: Session = Depends(get_db)):
    visible = (Review.product_id == product_id, Review.is_visible.is_(True))
    rows = db.execute(
        select(Review, User.full_name)
        .join(User, User.id == Review.user_id)
        .where(*visible)
        .order_by(Review.id.desc())
    ).all()
    avg = db.scalar(select(func.avg(Review.rating)).where(*visible))
    return {
        "average": round(float(avg), 1) if avg else None,
        "count": len(rows),
        "reviews": [
            {
                "name": name.split()[0],  # first name only, for privacy
                "rating": r.rating,
                "comment": r.comment,
                "date": r.created_at.date().isoformat(),
            }
            for r, name in rows
        ],
    }


@router.post("/api/products/{product_id}/reviews", status_code=201)
def add_review(
    product_id: int,
    payload: ReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not db.get(Product, product_id):
        raise HTTPException(404, "Product not found")

    bought = db.scalar(
        select(OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.user_id == user.id,
            Order.status == "delivered",
            OrderItem.product_id == product_id,
        )
        .limit(1)
    )
    if not bought:
        raise HTTPException(403, "Only customers who received this product can review it")

    db.add(
        Review(
            user_id=user.id,
            product_id=product_id,
            rating=payload.rating,
            comment=payload.comment.strip(),
        )
    )
    try:
        db.commit()
    except IntegrityError:  # unique (user, product) already used
        db.rollback()
        raise HTTPException(409, "You already reviewed this product")
    return {"message": "Thank you for your review"}


# ---------- admin moderation ----------
@router.get("/api/admin/reviews", dependencies=[Depends(require_admin)])
def admin_reviews(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Review, User.email, Product.name)
        .join(User, User.id == Review.user_id)
        .join(Product, Product.id == Review.product_id)
        .order_by(Review.id.desc())
        .limit(100)
    ).all()
    return [
        {
            "id": r.id,
            "product": product,
            "email": email,
            "rating": r.rating,
            "comment": r.comment,
            "is_visible": r.is_visible,
        }
        for r, email, product in rows
    ]


@router.patch("/api/admin/reviews/{review_id}", dependencies=[Depends(require_admin)])
def set_visible(review_id: int, payload: VisibleIn, db: Session = Depends(get_db)):
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, "Review not found")
    review.is_visible = payload.is_visible
    db.commit()
    return {"id": review_id, "is_visible": payload.is_visible}