from typing import Any

from support import sign_up


def save_one(client: Any, headers: dict[str, str]) -> str:
    body = {"goal_title": "G", "raw_input": "", "tasks": [{"title": "Task", "estimated_minutes": 30}]}
    response = client.post("/intake/save", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return str(response.json()["tasks"][0]["task_id"])


def test_priority_override_is_stored_and_flagged(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "override@example.com")
    task_id = save_one(client, headers)
    response = client.patch(f"/tasks/{task_id}", json={"priority": "urgent"}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["priority"] == "urgent"
    assert response.json()["priority_override"] is True


def test_postpone_increments_the_counter(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "postpone@example.com")
    task_id = save_one(client, headers)
    client.patch(f"/tasks/{task_id}", json={"postpone": True}, headers=headers)
    response = client.patch(f"/tasks/{task_id}", json={"postpone": True}, headers=headers)
    assert response.json()["postpone_count"] == 2


def test_task_list_returns_own_tasks_and_filters_by_status(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "list@example.com")
    other = sign_up(client, "list-other@example.com")
    task_id = save_one(client, headers)
    save_one(client, other)
    response = client.get("/tasks", headers=headers)
    assert response.status_code == 200, response.text
    tasks = response.json()["tasks"]
    assert [task["task_id"] for task in tasks] == [task_id]
    assert client.get("/tasks?status=Completed", headers=headers).json()["tasks"] == []
    assert len(client.get("/tasks?status=Pending", headers=headers).json()["tasks"]) == 1


def test_task_list_needs_a_signed_in_user(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    assert client.get("/tasks").status_code == 401


def test_empty_patch_is_rejected(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "empty@example.com")
    task_id = save_one(client, headers)
    assert client.patch(f"/tasks/{task_id}", json={}, headers=headers).status_code == 422


def test_other_users_task_is_not_found(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    owner = sign_up(client, "own@example.com")
    other = sign_up(client, "else@example.com")
    task_id = save_one(client, owner)
    assert client.patch(f"/tasks/{task_id}", json={"priority": "low"}, headers=other).status_code == 404


def test_completed_task_cannot_change(build_client) -> None:  # type: ignore[no-untyped-def]
    client, repo = build_client()
    headers = sign_up(client, "done@example.com")
    task_id = save_one(client, headers)
    user = repo.get_user_by_email("done@example.com")
    assert user is not None
    item = repo.get_item(user.user_id, f"TASK#{task_id}")
    assert item is not None
    repo.put_item(user.user_id, f"TASK#{task_id}", {**item, "status": "Completed"})
    assert client.patch(f"/tasks/{task_id}", json={"priority": "low"}, headers=headers).status_code == 409
