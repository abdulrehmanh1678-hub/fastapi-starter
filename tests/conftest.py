import os

# Settings are read at import time, so set test values before importing the app.
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-for-hs256")
os.environ.setdefault("LOG_LEVEL", "WARNING")

from collections.abc import Callable, Iterator

import bcrypt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.user import Role
from app.schemas.user import UserCreate
from app.services import users as user_service

API = "/api/v1"
PASSWORD = "correct-horse-battery"


# Set TEST_DATABASE_URL (e.g. a PostgreSQL URL) to run the suite against a real server.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(autouse=True)
def quick_hashes(monkeypatch):
    """bcrypt is slow on purpose. The tests hash hundreds of times, so they use its lowest cost."""
    gensalt = bcrypt.gensalt
    monkeypatch.setattr(bcrypt, "gensalt", lambda: gensalt(rounds=4))


def _make_engine():
    if TEST_DATABASE_URL:
        return create_engine(TEST_DATABASE_URL)
    return create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)


@pytest.fixture
def db_session() -> Iterator[Session]:
    """A clean database for every test: in-memory SQLite by default."""
    engine = _make_engine()
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(db_session: Session) -> Callable:
    counter = {"n": 0}

    def _make(email: str | None = None, role: Role = Role.USER, password: str = PASSWORD):
        counter["n"] += 1
        email = email or f"user{counter['n']}@example.com"
        return user_service.create(db_session, UserCreate(email=email, password=password), role=role)

    return _make


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    resp = client.post(f"{API}/auth/login", data={"username": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def auth_headers(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    return {"Authorization": f"Bearer {login(client, email, password)['access_token']}"}


@pytest.fixture
def user_headers(client: TestClient, make_user) -> dict[str, str]:
    user = make_user("alice@example.com")
    return auth_headers(client, user.email)


@pytest.fixture
def admin_headers(client: TestClient, make_user) -> dict[str, str]:
    admin = make_user("admin@example.com", role=Role.ADMIN)
    return auth_headers(client, admin.email)
