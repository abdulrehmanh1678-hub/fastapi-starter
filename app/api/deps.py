"""Reusable FastAPI dependencies: DB session, current user, role checks."""

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import TokenType, decode_token
from app.db.session import get_db
from app.models.user import Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_v1_prefix}/auth/login")

DbSession = Annotated[Session, Depends(get_db)]

_credentials_error = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def user_for_token(db: Session, token: str, token_type: TokenType) -> User | None:
    """Whose token this is, or None when it is forged, expired, of the wrong type or signed out."""
    try:
        payload = decode_token(token, token_type)
        user = db.get(User, int(payload["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        return None
    if user is None or payload.get("ver", 0) != user.token_version:
        return None
    return user


def get_current_user(db: DbSession, token: Annotated[str, Depends(oauth2_scheme)]) -> User:
    user = user_for_token(db, token, "access")
    if user is None:
        raise _credentials_error
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: Role):
    """Dependency factory: `Depends(require_role(Role.ADMIN))`."""

    def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return checker


AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]
