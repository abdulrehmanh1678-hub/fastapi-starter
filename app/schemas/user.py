from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator

from app.models.user import Role
from app.schemas.common import CleanStr, ORMModel, not_null


def _fits_bcrypt(password: str) -> str:
    """bcrypt reads 72 bytes at most, and many letters outside English take two or more."""
    if len(password.encode("utf-8")) > 72:
        raise ValueError(
            "Password is too long: at most 72 bytes, and letters with accents count for two or more"
        )
    return password


Password = Annotated[
    str, Field(min_length=8, max_length=72, description="8 to 72 characters"), AfterValidator(_fits_bcrypt)
]


class UserBase(BaseModel):
    email: EmailStr
    full_name: CleanStr | None = Field(default=None, max_length=200)


class UserCreate(UserBase):
    password: Password


class UserUpdateMe(BaseModel):
    full_name: CleanStr | None = Field(default=None, max_length=200)
    password: Password | None = None


class UserAdminUpdate(BaseModel):
    full_name: CleanStr | None = Field(default=None, max_length=200)
    role: Role | None = None
    is_active: bool | None = None

    _never_empty = field_validator("role", "is_active")(not_null)


class UserRead(ORMModel):
    id: int
    email: EmailStr
    full_name: str | None
    role: Role
    is_active: bool
    created_at: datetime
