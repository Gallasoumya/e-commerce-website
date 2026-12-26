from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255)]


class ProfileUpdate(BaseModel):
    full_name: Name


class AddressIn(BaseModel):
    line1: Line
    line2: str | None = Field(default=None, max_length=255)
    city: Name
    state: Name
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")
    phone: str = Field(pattern=r"^[6-9][0-9]{9}$")
    is_default: bool = False


class AddressOut(AddressIn):
    model_config = ConfigDict(from_attributes=True)

    id: int