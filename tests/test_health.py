import re

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import KeyValueFormatter
from app.main import create_app


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert "X-Request-ID" in resp.headers


def test_ready(client):
    assert client.get("/health/ready").json() == {"status": "ready"}


def test_request_id_is_echoed(client):
    resp = client.get("/health", headers={"X-Request-ID": "abc123"})
    assert resp.headers["X-Request-ID"] == "abc123"


@pytest.mark.parametrize("sent", ["", "x" * 65, "abc status=200", 'abc"', "<b>"])
def test_a_request_id_that_is_no_id_is_replaced(client, sent):
    given = client.get("/health", headers={"X-Request-ID": sent}).headers["X-Request-ID"]
    assert re.fullmatch("[0-9a-f]{32}", given)


def test_a_path_cannot_pass_for_other_fields_in_the_log(client, caplog):
    with caplog.at_level("INFO", logger="app"):
        client.get("/a status=200 user=admin%1B[2J")
    line = KeyValueFormatter("%(message)s").format(caplog.records[-1])
    assert 'path="/a status=200 user=admin\\u001b[2J" status=404' in line


@pytest.fixture
def broken(client):
    @client.app.get("/broken")
    def fail():
        raise RuntimeError("the database password is hunter2")

    return client


def test_an_unexpected_error_can_be_found_in_the_log_and_read_by_a_web_page(broken, caplog):
    origin = "http://localhost:3000"
    resp = broken.get("/broken", headers={"X-Request-ID": "find-me", "Origin": origin})
    assert resp.status_code == 500
    assert resp.json() == {
        "detail": "Internal server error",
        "code": "internal_error",
        "request_id": "find-me",
    }
    assert resp.headers["X-Request-ID"] == "find-me"
    assert resp.headers["Access-Control-Allow-Origin"] == origin
    failure = next(record for record in caplog.records if record.message == "request failed")
    assert (failure.request_id, failure.path) == ("find-me", "/broken")
    assert "hunter2" in str(failure.exc_info[1])


def test_debug_mode_shows_the_traceback():
    app = create_app(Settings(debug=True, secret_key="k" * 40))

    @app.get("/broken")
    def fail():
        raise RuntimeError("look here")

    resp = TestClient(app, raise_server_exceptions=False).get("/broken", headers={"Accept": "text/html"})
    assert resp.status_code == 500
    assert "look here" in resp.text


def test_openapi_available(client):
    resp = client.get("/api/v1/openapi.json")
    assert resp.status_code == 200
    assert "/api/v1/tasks" in resp.json()["paths"]
