from datetime import timedelta

from app.core.security import create_token
from app.services import users as user_service
from tests.conftest import API, PASSWORD, auth_headers, login


def test_register_and_me(client):
    resp = client.post(
        f"{API}/auth/register",
        json={"email": "New@Example.com", "password": PASSWORD, "full_name": "New User"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "new@example.com"
    assert body["role"] == "user"
    assert "hashed_password" not in body

    me = client.get(f"{API}/auth/me", headers=auth_headers(client, "new@example.com"))
    assert me.status_code == 200
    assert me.json()["full_name"] == "New User"


def test_register_duplicate_email(client, make_user):
    make_user("dup@example.com")
    resp = client.post(f"{API}/auth/register", json={"email": "dup@example.com", "password": PASSWORD})
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


def test_register_validates_input(client):
    resp = client.post(f"{API}/auth/register", json={"email": "not-an-email", "password": "short"})
    assert resp.status_code == 422


def test_a_password_that_bcrypt_cannot_read_whole_is_refused(client, user_headers):
    long = "\u067e" * 40  # 40 letters, 80 bytes
    resp = client.post(f"{API}/auth/register", json={"email": "new@example.com", "password": long})
    assert resp.status_code == 422
    assert "72 bytes" in resp.text
    assert client.patch(f"{API}/users/me", json={"password": long}, headers=user_headers).status_code == 422
    fits = {"email": "new@example.com", "password": "\u067e" * 36}
    assert client.post(f"{API}/auth/register", json=fits).status_code == 201


def test_login_wrong_password(client, make_user):
    make_user("bob@example.com")
    resp = client.post(
        f"{API}/auth/login", data={"username": "bob@example.com", "password": "wrong-password"}
    )
    assert resp.status_code == 401


def test_login_unknown_user(client):
    resp = client.post(f"{API}/auth/login", data={"username": "ghost@example.com", "password": PASSWORD})
    assert resp.status_code == 401


def test_an_unknown_email_costs_as_much_as_a_wrong_password(client, make_user, monkeypatch):
    checked = []
    monkeypatch.setattr(user_service, "verify_password", lambda *args: checked.append(args) or False)
    for email in (make_user().email, "nobody@example.com"):
        resp = client.post(f"{API}/auth/login", data={"username": email, "password": "wrong-password"})
        assert resp.status_code == 401
    assert len(checked) == 2
    assert all(hashed.startswith("$2b$") for _, hashed in checked)


def test_inactive_user_cannot_login(client, make_user, db_session):
    user = make_user("sleepy@example.com")
    user.is_active = False
    db_session.commit()
    resp = client.post(f"{API}/auth/login", data={"username": user.email, "password": PASSWORD})
    assert resp.status_code == 403


def test_protected_route_requires_token(client):
    assert client.get(f"{API}/auth/me").status_code == 401


def test_garbage_token_rejected(client):
    resp = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert resp.status_code == 401


def test_expired_token_rejected(client, make_user):
    user = make_user()
    token = create_token(user.id, "access", expires_delta=timedelta(seconds=-1))
    resp = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_refresh_token_cannot_be_used_as_access(client, make_user):
    user = make_user()
    tokens = login(client, user.email)
    resp = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert resp.status_code == 401


def test_token_for_deleted_user_rejected(client, make_user, db_session):
    user = make_user()
    headers = auth_headers(client, user.email)
    db_session.delete(user)
    db_session.commit()
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401


def test_deactivated_user_token_forbidden(client, make_user, db_session):
    user = make_user()
    headers = auth_headers(client, user.email)
    user.is_active = False
    db_session.commit()
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 403


def test_refresh_flow(client, make_user):
    user = make_user()
    tokens = login(client, user.email)
    resp = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 200
    new = resp.json()
    assert new["access_token"] != tokens["access_token"]
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {new['access_token']}"})
    assert me.status_code == 200


def test_refresh_rejects_access_token(client, make_user):
    user = make_user()
    tokens = login(client, user.email)
    resp = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert resp.status_code == 401


def test_refresh_rejects_inactive_user(client, make_user, db_session):
    user = make_user()
    tokens = login(client, user.email)
    user.is_active = False
    db_session.commit()
    resp = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 401
