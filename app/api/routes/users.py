from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.models.user import Role, User
from app.schemas.common import Page
from app.schemas.user import UserAdminUpdate, UserRead, UserUpdateMe
from app.services import users as user_service
from app.services.pagination import paginate

router = APIRouter(prefix="/users", tags=["users"])


@router.patch("/me", response_model=UserRead, summary="Update your own profile or password")
def update_me(data: UserUpdateMe, user: CurrentUser, db: DbSession) -> User:
    return user_service.update_me(db, user, data)


@router.get("", response_model=Page[UserRead], summary="List users (admin only)")
def list_users(
    _: AdminUser,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    role: Role | None = None,
    is_active: bool | None = None,
) -> dict:
    stmt = select(User).order_by(User.id)
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    return paginate(db, stmt, page, size)


@router.get("/{user_id}", response_model=UserRead, summary="Get a user (admin only)")
def get_user(user_id: int, _: AdminUser, db: DbSession) -> User:
    return user_service.get(db, user_id)


@router.patch("/{user_id}", response_model=UserRead, summary="Change role or status (admin only)")
def update_user(user_id: int, data: UserAdminUpdate, _: AdminUser, db: DbSession) -> User:
    return user_service.admin_update(db, user_service.get(db, user_id), data)
