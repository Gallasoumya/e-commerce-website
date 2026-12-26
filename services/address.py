from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Address
from app.schemas.address import AddressIn


def list_addresses(db: Session, user_id: int) -> list[Address]:
    query = select(Address).where(Address.user_id == user_id).order_by(Address.id)
    return list(db.scalars(query))


def get_address(db: Session, user_id: int, address_id: int) -> Address | None:
    query = select(Address).where(Address.id == address_id, Address.user_id == user_id)
    return db.scalar(query)


def save_address(
    db: Session, user_id: int, data: AddressIn, address: Address | None = None
) -> Address:
    if address is None:
        address = Address(user_id=user_id)
    if data.is_default:  # only one default per user
        db.execute(
            update(Address).where(Address.user_id == user_id).values(is_default=False)
        )
    for field, value in data.model_dump().items():
        setattr(address, field, value)
    db.add(address)
    db.commit()
    db.refresh(address)
    return address