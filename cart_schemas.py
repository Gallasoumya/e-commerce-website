from decimal import Decimal

from pydantic import BaseModel, Field


class CartAdd(BaseModel):
    product_id: int
    quantity: int = Field(default=1, ge=1, le=10)


class CartUpdate(BaseModel):
    quantity: int = Field(ge=1, le=10)


class CartLine(BaseModel):
    product_id: int
    name: str
    slug: str
    image: str | None
    unit_price: Decimal
    quantity: int
    line_total: Decimal
    stock: int
    available: bool


class CartOut(BaseModel):
    items: list[CartLine]
    item_count: int
    subtotal: Decimal