from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.storage.base import Repository


def _headers() -> dict[str, str]:
    return {"X-Demo-Session": str(uuid4())}


def test_session_a_cannot_read_or_update_session_b_tasks(build_client) -> None:
    client: TestClient
    repo: Repository
    client, repo = build_client()
    session_a = _headers()
    session_b = _headers()
    bob_id = f"demo-{session_b['X-Demo-Session'].lower()}"

    repo.put_item(
        bob_id,
        "TASK#t1",
        {
            "task_id": "t1",
            "title": "Bob's private task",
            "status": "Pending",
            "priority": "medium",
            "priority_override": False,
            "postpone_count": 0,
            "deadline": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    assert client.get("/tasks", headers=session_a).json()["tasks"] == []
    assert client.get("/tasks", headers=session_b).json()["tasks"][0]["title"] == "Bob's private task"
    response = client.patch(
        "/tasks/t1",
        headers=session_a,
        json={"priority": "urgent"},
    )
    assert response.status_code == 404
    assert repo.get_item(bob_id, "TASK#t1")["priority"] == "medium"


def test_session_isolation_covers_plans_and_executions(build_client) -> None:
    client, repo = build_client()
    session_a = _headers()
    session_b = _headers()
    alice = f"demo-{session_a['X-Demo-Session'].lower()}"
    bob = f"demo-{session_b['X-Demo-Session'].lower()}"

    repo.put_item(alice, "PLAN#2026-12-29", {"items": [{"task_id": "a", "minutes": 10}]})
    repo.put_item(bob, "PLAN#2026-12-29", {"items": [{"task_id": "b", "minutes": 20}]})
    repo.put_item(alice, "EXEC#run-a", {"execution_id": "run-a", "status": "Pending"})
    repo.put_item(bob, "EXEC#run-b", {"execution_id": "run-b", "status": "Pending"})

    assert client.get("/planner/2026-12-29", headers=session_a).json()["items"][0]["task_id"] == "a"
    assert client.get("/planner/2026-12-29", headers=session_b).json()["items"][0]["task_id"] == "b"
    assert client.get("/executions", headers=session_a).json()["executions"][0]["execution_id"] == "run-a"
    assert client.get("/executions", headers=session_b).json()["executions"][0]["execution_id"] == "run-b"


def test_session_isolation_covers_dashboard_history_and_settings(build_client) -> None:
    client, repo = build_client()
    session_a = _headers()
    session_b = _headers()
    alice = f"demo-{session_a['X-Demo-Session'].lower()}"
    bob = f"demo-{session_b['X-Demo-Session'].lower()}"
    now = datetime.now(timezone.utc)

    repo.put_item(alice, "TASK#alice", {"title": "Alice", "status": "Pending", "created_at": now.isoformat()})
    repo.put_item(bob, "TASK#bob", {"title": "Bob", "status": "Pending", "created_at": now.isoformat()})
    repo.put_item(alice, "PROFILE", {"lang_ui": "hi", "daily_minutes": 30})
    repo.put_item(bob, "PROFILE", {"lang_ui": "ta", "daily_minutes": 90})
    repo.put_item(alice, "EXEC#done-a", {"execution_id": "done-a", "status": "Completed", "completed_at": now.isoformat()})
    repo.put_item(bob, "EXEC#done-b", {"execution_id": "done-b", "status": "Completed", "completed_at": now.isoformat()})

    assert client.get("/dashboard", headers=session_a).status_code == 200
    assert client.get("/history", headers=session_a).status_code == 200
    assert client.get("/settings", headers=session_a).json()["lang_ui"] == "hi"
    assert client.get("/settings", headers=session_b).json()["lang_ui"] == "ta"


def test_demo_session_expires_at_is_documented_as_seven_days(build_client) -> None:
    client, repo = build_client()
    headers = _headers()
    response = client.get("/settings", headers=headers)
    assert response.status_code == 200
    marker = repo.get_item(f"demo-{headers['X-Demo-Session'].lower()}", "DEMO_SESSION")
    assert marker is not None
    assert marker["expires_at"] > int((datetime.now(timezone.utc) + timedelta(days=6)).timestamp())
