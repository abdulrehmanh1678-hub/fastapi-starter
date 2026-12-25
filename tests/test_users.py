import pytest

from tests.conftest import API, auth_headers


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
