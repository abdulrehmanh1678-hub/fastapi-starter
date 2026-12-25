import json

import pytest

from app.models.user import Role
from tests.conftest import API, auth_headers


def create(client, headers, **overrides):
    payload = {"title": "Write docs", "priority": "medium"} | overrides
    resp = client.post(f"{API}/tasks", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def titles(client, headers, **params):
    resp = client.get(f"{API}/tasks", params=params, headers=headers)
    assert resp.status_code == 200, resp.text
    return [task["title"] for task in resp.json()["items"]]


def test_crud_lifecycle(client, user_headers):
    task = create(client, user_headers, description="README and API docs", due_date="2027-01-15")
    assert task["status"] == "todo"

    got = client.get(f"{API}/tasks/{task['id']}", headers=user_headers)
    assert got.status_code == 200
    assert got.json()["description"] == "README and API docs"

    upd = client.patch(f"{API}/tasks/{task['id']}", json={"status": "done"}, headers=user_headers)
    assert upd.status_code == 200
    assert upd.json()["status"] == "done"
    assert upd.json()["title"] == "Write docs"  # untouched fields stay

    assert client.delete(f"{API}/tasks/{task['id']}", headers=user_headers).status_code == 204
    assert client.get(f"{API}/tasks/{task['id']}", headers=user_headers).status_code == 404


def test_validation(client, user_headers):
    resp = client.post(f"{API}/tasks", json={"title": ""}, headers=user_headers)
    assert resp.status_code == 422
    resp = client.post(f"{API}/tasks", json={"title": "x", "priority": "urgent"}, headers=user_headers)
    assert resp.status_code == 422


@pytest.mark.parametrize("field", ["title", "status", "priority"])
def test_null_does_not_empty_a_field_that_every_task_has(client, user_headers, field):
    url = f"{API}/tasks/{create(client, user_headers, due_date='2027-01-15')['id']}"
    resp = client.patch(url, json={field: None}, headers=user_headers)
    assert resp.status_code == 422
    assert "Can't be null" in resp.text
    cleared = client.patch(url, json={"due_date": None}, headers=user_headers)
    assert (cleared.status_code, cleared.json()["due_date"]) == (200, None)


def test_users_cannot_see_each_others_tasks(client, make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    ha, hb = auth_headers(client, a.email), auth_headers(client, b.email)
    task = create(client, ha)

    assert client.get(f"{API}/tasks/{task['id']}", headers=hb).status_code == 404
    assert client.patch(f"{API}/tasks/{task['id']}", json={"title": "hack"}, headers=hb).status_code == 404
    assert client.delete(f"{API}/tasks/{task['id']}", headers=hb).status_code == 404
    assert client.get(f"{API}/tasks", headers=hb).json()["total"] == 0


def test_admin_sees_all_and_filters_by_owner(client, make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    admin = make_user("root@example.com", role=Role.ADMIN)
    create(client, auth_headers(client, a.email))
    create(client, auth_headers(client, b.email))
    ha = auth_headers(client, admin.email)

    assert client.get(f"{API}/tasks", headers=ha).json()["total"] == 2
    only_a = client.get(f"{API}/tasks", params={"owner_id": a.id}, headers=ha).json()
    assert only_a["total"] == 1
    assert only_a["items"][0]["owner_id"] == a.id


def test_owner_id_filter_ignored_for_regular_users(client, make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    hb = auth_headers(client, b.email)
    create(client, auth_headers(client, a.email))
    assert client.get(f"{API}/tasks", params={"owner_id": a.id}, headers=hb).json()["total"] == 0


def test_pagination(client, user_headers):
    for i in range(25):
        create(client, user_headers, title=f"Task {i:02d}")
    page1 = client.get(f"{API}/tasks", params={"size": 10, "sort": "title"}, headers=user_headers).json()
    assert page1["total"] == 25
    assert page1["pages"] == 3
    assert [t["title"] for t in page1["items"]][:2] == ["Task 00", "Task 01"]

    page3 = client.get(
        f"{API}/tasks", params={"size": 10, "page": 3, "sort": "title"}, headers=user_headers
    ).json()
    assert len(page3["items"]) == 5

    empty = client.get(f"{API}/tasks", params={"page": 10}, headers=user_headers).json()
    assert empty["items"] == []


def test_empty_list(client, user_headers):
    body = client.get(f"{API}/tasks", headers=user_headers).json()
    assert body == {"items": [], "total": 0, "page": 1, "size": 20, "pages": 0}


@pytest.mark.parametrize("size", [0, 101])
def test_page_size_bounds(client, user_headers, size):
    assert client.get(f"{API}/tasks", params={"size": size}, headers=user_headers).status_code == 422


HUGE = 99999999999999999999


@pytest.mark.parametrize("path", [f"tasks/{HUGE}", "tasks/0", f"tasks?page={HUGE}", f"tasks?owner_id={HUGE}"])
def test_numbers_that_no_column_can_hold(client, admin_headers, path):
    assert client.get(f"{API}/{path}", headers=admin_headers).status_code == 422


def test_text_that_cannot_be_stored_is_refused_before_the_database_sees_it(client, user_headers):
    headers = user_headers | {"Content-Type": "application/json"}
    for bad in ("a\0b", "half an emoji \ud83c"):
        for fields in (
            {"title": bad},
            {"title": "ok", "description": bad},
            {"title": "ok", bad: 1, "status": 1},
        ):
            resp = client.post(f"{API}/tasks", content=json.dumps(fields), headers=headers)
            assert resp.status_code == 422, resp.text
    assert client.get(f"{API}/tasks", params={"q": "a\0b"}, headers=user_headers).status_code == 422
    assert client.patch(f"{API}/users/me", json={"full_name": "\0"}, headers=user_headers).status_code == 422


def test_filters(client, user_headers):
    create(
        client,
        user_headers,
        title="Fix login bug",
        priority="high",
        status="in_progress",
        due_date="2027-01-01",
    )
    create(
        client,
        user_headers,
        title="Plan sprint",
        priority="low",
        description="bug triage too",
        due_date="2027-02-01",
    )
    create(client, user_headers, title="Deploy", priority="high", status="done")

    def titles(**params):
        items = client.get(f"{API}/tasks", params=params | {"sort": "title"}, headers=user_headers).json()[
            "items"
        ]
        return [t["title"] for t in items]

    assert titles(priority="high") == ["Deploy", "Fix login bug"]
    assert titles(status="in_progress") == ["Fix login bug"]
    assert titles(q="BUG") == ["Fix login bug", "Plan sprint"]  # title or description, case-insensitive
    assert titles(due_before="2027-01-15") == ["Fix login bug"]
    assert titles(due_after="2027-01-15") == ["Plan sprint"]
    assert titles(priority="high", status="done") == ["Deploy"]


def test_sorting(client, user_headers):
    create(client, user_headers, title="B", due_date="2027-03-01")
    create(client, user_headers, title="A", due_date="2027-01-01")
    create(client, user_headers, title="C", due_date="2027-02-01")

    def order(sort):
        items = client.get(f"{API}/tasks", params={"sort": sort}, headers=user_headers).json()["items"]
        return [t["title"] for t in items]

    assert order("due_date") == ["A", "C", "B"]
    assert order("-due_date") == ["B", "C", "A"]
    assert order("-title") == ["C", "B", "A"]
    assert order("-created_at") == ["C", "A", "B"]
    assert client.get(f"{API}/tasks", params={"sort": "owner"}, headers=user_headers).status_code == 422


def test_priority_sorts_by_meaning(client, user_headers):
    for priority in ("medium", "high", "low"):
        create(client, user_headers, title=priority, priority=priority)
    assert titles(client, user_headers, sort="priority") == ["low", "medium", "high"]
    assert titles(client, user_headers, sort="-priority") == ["high", "medium", "low"]


def test_tasks_without_a_due_date_come_last(client, user_headers):
    create(client, user_headers, title="some day")
    create(client, user_headers, title="late", due_date="2027-03-01")
    create(client, user_headers, title="early", due_date="2027-01-01")
    assert titles(client, user_headers, sort="due_date") == ["early", "late", "some day"]
    assert titles(client, user_headers, sort="-due_date") == ["late", "early", "some day"]


def test_search_takes_wildcards_and_accents_as_they_are(client, user_headers):
    for title in ("100% done", "1000 done", "snake_case", "snakeXcase", "back\\slash", "École du soir"):
        create(client, user_headers, title=title)
    assert titles(client, user_headers, q="100%") == ["100% done"]
    assert titles(client, user_headers, q="e_c") == ["snake_case"]
    assert titles(client, user_headers, q="k\\s") == ["back\\slash"]
    assert titles(client, user_headers, q="École") == ["École du soir"]


def test_deleting_user_cascades_tasks(client, make_user, db_session):
    from app.models.task import Task

    user = make_user()
    create(client, auth_headers(client, user.email))
    db_session.delete(user)
    db_session.commit()
    assert db_session.query(Task).count() == 0
