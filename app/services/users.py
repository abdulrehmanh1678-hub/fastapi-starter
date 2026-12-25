import logging
from functools import lru_cache
from secrets import token_urlsafe

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.security import hash_password, verify_password
from app.models.user import Role, User
from app.schemas.user import UserAdminUpdate, UserCreate, UserUpdateMe

logger = logging.getLogger(__name__)

_POWERS = ("role", "is_active")


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def get(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    return user


def create(db: Session, data: UserCreate, role: Role = Role.USER) -> User:
    if get_by_email(db, data.email):
        raise ConflictError("Email already registered")
    user = User(
        email=data.email.lower(),
        full_name=data.full_name,
        hashed_password=hash_password(data.password),
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # somebody else took the email since the look above
        db.rollback()
        raise ConflictError("Email already registered") from None
    db.refresh(user)
    logger.info("user registered", extra={"user_id": user.id})
    return user


@lru_cache
def _nobodys_hash() -> str:
    return hash_password(token_urlsafe(16))


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = get_by_email(db, email)
    # An unknown email gets a hash to check too. Answering sooner would tell which emails have an account.
    matches = verify_password(password, user.hashed_password if user else _nobodys_hash())
    return user if matches else None


def update_me(db: Session, user: User, data: UserUpdateMe) -> User:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


def end_sessions(db: Session, user: User) -> None:
    """Every token issued to this user so far stops working."""
    user.token_version = User.token_version + 1  # counted by the database, in case two requests do it at once
    db.commit()
    db.refresh(user)
    logger.info("sessions ended", extra={"user_id": user.id})


def change_password(db: Session, user: User, current: str, new: str) -> User:
    if not verify_password(current, user.hashed_password):
        raise PermissionDeniedError("Current password is wrong")
    user.hashed_password = hash_password(new)
    end_sessions(db, user)
    return user


def admin_update(db: Session, admin: User, user: User, data: UserAdminUpdate) -> User:
    changes = data.model_dump(exclude_unset=True)
    if user.id == admin.id and any(
        getattr(user, key) != changes.get(key, getattr(user, key)) for key in _POWERS
    ):
        raise ConflictError("You can't take away your own admin role or access. Ask another admin to")
    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    logger.info("user updated by admin", extra={"user_id": user.id})
    return user


def ensure_admin(db: Session, email: str, password: str) -> User:
    """Create the bootstrap admin if it doesn't exist yet. Safe to call on every start."""
    existing = get_by_email(db, email)
    if existing:
        return existing
    try:
        return create(db, UserCreate(email=email, password=password), role=Role.ADMIN)
    except ConflictError:  # several workers start at once, and another one was first
        return db.scalars(select(User).where(User.email == email.lower())).one()
