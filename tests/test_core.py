import json
import logging
import re
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, text

from app.core.config import Settings
from app.core.logging import JsonFormatter, configure_logging
from app.core.security import hash_password, verify_password
from app.db.base import Base
from app.services import users as user_service


def test_password_hashing():
    hashed = hash_password("s3cret-password")
    assert hashed != "s3cret-password"
    assert verify_password("s3cret-password", hashed)
    assert not verify_password("wrong", hashed)
    assert not verify_password("anything", "not-a-bcrypt-hash")


def test_postgres_scheme_is_normalised():
    s = Settings(database_url="postgres://u:p@db:5432/app")
    assert s.database_url.startswith("postgresql+psycopg2://")
    assert not s.is_sqlite
    assert Settings(database_url="sqlite:///x.db").is_sqlite


def test_production_does_not_start_with_a_secret_from_the_repository():
    root = Path(__file__).parent.parent
    printed = {
        Settings.model_fields["secret_key"].default,
        re.search(r"^SECRET_KEY=(\S+)", (root / ".env.example").read_text(), re.M)[1],
        re.search(r"SECRET_KEY:-([^}]+)", (root / "docker-compose.yml").read_text())[1],
    }
    assert len(printed) == 3
    for secret in printed:
        with pytest.raises(ValidationError, match="Make your own"):
            Settings(secret_key=secret, environment="production")
        assert Settings(secret_key=secret, environment="development").secret_key == secret
    assert Settings(secret_key="k" * 40, environment="production").environment == "production"


def test_a_settings_error_does_not_print_the_secret():
    with pytest.raises(ValidationError) as error:
        Settings(secret_key="too-short-but-mine")
    assert "secret_key" in str(error.value)
    assert "too-short-but-mine" not in str(error.value)


def test_json_formatter_includes_extras():
    record = logging.LogRecord("app", logging.INFO, __file__, 1, "hello", None, None)
    record.request_id = "r1"
    out = json.loads(JsonFormatter().format(record))
    assert out["message"] == "hello"
    assert out["request_id"] == "r1"
    assert out["level"] == "INFO"


def test_json_formatter_includes_exception():
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = logging.LogRecord("app", logging.ERROR, __file__, 1, "failed", None, sys.exc_info())
    assert "boom" in json.loads(JsonFormatter().format(record))["exc_info"]


def test_configure_logging_switches_formatter():
    configure_logging("DEBUG", json_output=True)
    assert isinstance(logging.getLogger().handlers[0].formatter, JsonFormatter)
    configure_logging("WARNING", json_output=False)
    assert logging.getLogger().level == logging.WARNING
    logging.getLogger("t").warning("kv", extra={"k": "v"})  # exercises the key=value formatter


def test_ensure_admin_is_idempotent(db_session):
    first = user_service.ensure_admin(db_session, "boss@example.com", "admin-password-1")
    second = user_service.ensure_admin(db_session, "boss@example.com", "admin-password-1")
    assert first.id == second.id
    assert first.is_admin


def test_bootstrap_admin_on_startup(monkeypatch, db_session):
    from app import main

    monkeypatch.setattr(main, "SessionLocal", lambda: _NoClose(db_session))
    settings = Settings(first_admin_email="root@example.com", first_admin_password="root-password-1")
    main._bootstrap_admin(settings)
    assert user_service.get_by_email(db_session, "root@example.com").is_admin
    main._bootstrap_admin(Settings())  # no-op without credentials


class _NoClose:
    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, *exc):
        return False


def test_migrations_upgrade_and_downgrade(tmp_path):
    from tests.conftest import TEST_DATABASE_URL

    url = TEST_DATABASE_URL or f"sqlite:///{tmp_path / 'migrate.db'}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    assert {"users", "tasks", "alembic_version"} <= set(inspect(engine).get_table_names())
    # A model changed without a migration works in every other test, and breaks the first real deployment.
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))
    engine.dispose()


def test_get_db_yields_and_closes_session():
    from app.db.session import get_db

    gen = get_db()
    session = next(gen)
    assert session.is_active
    gen.close()
