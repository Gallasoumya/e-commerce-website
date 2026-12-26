from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Address, User
from app.schemas.address import AddressIn, AddressOut, ProfileUpdate
from app.schemas.user import UserOut
from app.services import address as service

router = APIRouter(prefix="/profile", tags=["profile"])


def owned_address(
    address_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Address:
    address = service.get_address(db, user.id, address_id)
    if address is None:
        raise HTTPException(status_code=404, detail="Address not found")
    return address


@router.put("", response_model=UserOut)
def update_profile(
    data: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.full_name = data.full_name
    db.commit()
    db.refresh(user)
    return user


@router.get("/addresses", response_model=list[AddressOut])
def list_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return service.list_addresses(db, user.id)


@router.post("/addresses", response_model=AddressOut, status_code=201)
def create(
    data: AddressIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.save_address(db, user.id, data)


@router.put("/addresses/{address_id}", response_model=AddressOut)
def edit(
    data: AddressIn,
    address: Address = Depends(owned_address),
    db: Session = Depends(get_db),
):
    return service.save_address(db, address.user_id, data, address)


@router.delete("/addresses/{address_id}", status_code=204)
def delete(address: Address = Depends(owned_address), db: Session = Depends(get_db)):
    db.delete(address)
    db.commit()