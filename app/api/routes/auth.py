from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, DbSession, user_for_token
from app.core.security import create_token
from app.models.user import User
from app.schemas.auth import PasswordChange, RefreshRequest, TokenPair
from app.schemas.user import UserCreate, UserRead
from app.services import users as user_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue(user: User) -> TokenPair:
    return TokenPair(
        access_token=create_token(user.id, "access", version=user.token_version),
        refresh_token=create_token(user.id, "refresh", version=user.token_version),
    )


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, db: DbSession) -> User:
    return user_service.create(db, data)


@router.post("/login", response_model=TokenPair, summary="Log in with email and password")
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession) -> TokenPair:
    # OAuth2 form uses the field name "username"; we treat it as the email.
    user = user_service.authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    return _issue(user)


@router.post("/refresh", response_model=TokenPair, summary="Exchange a refresh token for a new pair")
def refresh(body: RefreshRequest, db: DbSession) -> TokenPair:
    user = user_for_token(db, body.refresh_token, "refresh")
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    return _issue(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out on every device")
def logout(user: CurrentUser, db: DbSession) -> None:
    user_service.end_sessions(db, user)


@router.post("/password", response_model=TokenPair, summary="Change your password and sign out elsewhere")
def change_password(data: PasswordChange, user: CurrentUser, db: DbSession) -> TokenPair:
    return _issue(user_service.change_password(db, user, data.current_password, data.new_password))


@router.get("/me", response_model=UserRead)
def me(user: CurrentUser) -> User:
    return user
