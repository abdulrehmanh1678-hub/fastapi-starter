import pytest

from app.models.user import Role
from app.services import users as user_service
from tests.conftest import API, PASSWORD, auth_headers


def test_update_me(client, make_user):
    user = make_user("me@example.com")
    headers = auth_headers(client, user.email)
    resp = client.patch(f"{API}/users/me", json={"full_name": "Renamed"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["full_name"] == "Renamed"


def test_update_me_clears_a_name_and_refuses_what_it_does_not_change(client, user_headers):
    client.patch(f"{API}/users/me", json={"full_name": "Named"}, headers=user_headers)
    cleared = client.patch(f"{API}/users/me", json={"full_name": None}, headers=user_headers)
    assert cleared.json()["full_name"] is None
    for fields in ({"password": "a-brand-new-password"}, {"role": "admin"}):
        assert client.patch(f"{API}/users/me", json=fields, headers=user_headers).status_code == 422


def test_regular_user_cannot_list_users(client, user_headers):
    assert client.get(f"{API}/users", headers=user_headers).status_code == 403


def test_admin_lists_and_filters_users(client, admin_headers, make_user):
    make_user()
    make_user()
    resp = client.get(f"{API}/users", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 3

    admins = client.get(f"{API}/users", params={"role": "admin"}, headers=admin_headers).json()
    assert admins["total"] == 1

    active = client.get(f"{API}/users", params={"is_active": True}, headers=admin_headers).json()
    assert active["total"] == 3


def test_admin_gets_and_updates_user(client, admin_headers, make_user):
    target = make_user("target@example.com")
    resp = client.get(f"{API}/users/{target.id}", headers=admin_headers)
    assert resp.status_code == 200

    resp = client.patch(
        f"{API}/users/{target.id}", json={"role": "admin", "is_active": False}, headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"
    assert resp.json()["is_active"] is False


def test_admin_get_missing_user(client, admin_headers):
    resp = client.get(f"{API}/users/9999", headers=admin_headers)
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


@pytest.mark.parametrize("field", ["role", "is_active"])
def test_null_does_not_empty_a_role_or_status(client, admin_headers, make_user, field):
    resp = client.patch(f"{API}/users/{make_user().id}", json={field: None}, headers=admin_headers)
    assert resp.status_code == 422


@pytest.mark.parametrize("change", [{"role": "user"}, {"is_active": False}])
def test_an_admin_cannot_lock_themself_out(client, admin_headers, make_user, change):
    me = client.get(f"{API}/auth/me", headers=admin_headers).json()["id"]
    assert client.patch(f"{API}/users/{me}", json=change, headers=admin_headers).status_code == 409
    kept = {"role": "admin", "is_active": True, "full_name": "The Admin"}
    assert client.patch(f"{API}/users/{me}", json=kept, headers=admin_headers).status_code == 200
    second = make_user(role=Role.ADMIN).id
    assert client.patch(f"{API}/users/{second}", json=change, headers=admin_headers).status_code == 200


@pytest.fixture
def looks_free(monkeypatch):
    """What a request sees when another one takes the email between its check and its insert."""
    monkeypatch.setattr(user_service, "get_by_email", lambda db, email: None)


def test_two_sign_ups_at_once_give_one_account(client, make_user, looks_free):
    make_user("taken@example.com")
    resp = client.post(f"{API}/auth/register", json={"email": "Taken@example.com", "password": PASSWORD})
    assert (resp.status_code, resp.json()["detail"]) == (409, "Email already registered")


def test_several_workers_can_start_at_once(db_session, make_user, looks_free):
    first = make_user("admin@example.com", role=Role.ADMIN)
    assert user_service.ensure_admin(db_session, "admin@example.com", PASSWORD).id == first.id
