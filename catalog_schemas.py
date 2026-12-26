from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    is_active: bool


class ProductCreate(BaseModel):
    category_id: int
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=1)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    stock: int = Field(ge=0)


class ProductUpdate(BaseModel):
    category_id: int | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, min_length=1)
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    stock: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category_id: int
    name: str
    slug: str
    description: str
    price: Decimal
    stock: int
    is_active: bool

class ImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    file_path: str
    position: int

class ImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    file_path: str
    position: int

class ProductPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    description: str
    price: Decimal
    stock: int
    category_id: int
    images: list[ImageOut]


class ProductPage(BaseModel):
    items: list[ProductPublic]
    total: int
    page: int
    size: int

class ProductAdminOut(ProductOut):
    images: list[ImageOut] = []



class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None