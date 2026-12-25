from datetime import datetime, timedelta, timezone
from typing import Any

from app.storage.base import log_key
from app.storage.memory import MemoryRepository
from support import sign_up


def seed(repo: MemoryRepository, user_id: str) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    today = now.date()
    yesterday = (today - timedelta(days=1)).isoformat()
    three_days_ago = (now - timedelta(days=3)).isoformat()
    now_iso = now.isoformat()
    tasks: list[dict[str, Any]] = [
        {"task_id": "1" * 32, "title": "Late", "status": "Pending", "priority": "high",
         "deadline": yesterday, "estimated_minutes": 30, "postpone_count": 0,
         "created_at": three_days_ago, "updated_at": three_days_ago},
        {"task_id": "2" * 32, "title": "Done today", "status": "Completed", "priority": "medium",
         "deadline": None, "estimated_minutes": 30, "postpone_count": 0,
         "created_at": three_days_ago, "updated_at": now_iso},
        {"task_id": "3" * 32, "title": "Started", "status": "Planned", "priority": "low",
         "deadline": None, "estimated_minutes": 30, "postpone_count": 0,
         "created_at": now_iso, "updated_at": now_iso},
        {"task_id": "4" * 32, "title": "Done earlier", "status": "Completed", "priority": "low",
         "deadline": None, "estimated_minutes": 30, "postpone_count": 0,
         "created_at": three_days_ago, "updated_at": three_days_ago},
    ]
    for task in tasks:
        repo.put_item(user_id, f"TASK#{task['task_id']}", task)
    repo.put_item(user_id, "EXEC#run", {"execution_id": "run", "task_id": "3" * 32, "tool": "draft_message",
                                        "args": {}, "status": "Running", "batch_id": None, "output": None,
                                        "error": None, "retries": 0, "created_at": now_iso, "updated_at": now_iso})
    repo.put_item(user_id, "EXEC#done", {"execution_id": "done", "task_id": "2" * 32, "tool": "generate_document",
                                         "args": {}, "status": "Completed", "batch_id": None, "output": {},
                                         "error": None, "retries": 0, "created_at": three_days_ago,
                                         "updated_at": three_days_ago})
    repo.put_item(user_id, log_key("2" * 32, now_iso), {"ts": now_iso, "from_status": "Running",
                                                       "to_status": "Completed", "actor": "tool",
                                                       "reason": "Verified."})
    repo.put_item(user_id, log_key("1" * 32, three_days_ago), {"ts": three_days_ago, "from_status": "Planned",
                                                              "to_status": "Pending", "actor": "agent",
                                                              "reason": "Reset."})
    return {"today": today.isoformat(), "three_days_ago": three_days_ago[:10]}


def user_id_for(repo: MemoryRepository, email: str) -> str:
    user = repo.get_user_by_email(email)
    assert user is not None
    return user.user_id


def test_dashboard_totals_weekly_progress_and_flags(build_client) -> None:  # type: ignore[no-untyped-def]
    client, repo = build_client()
    headers = sign_up(client, "dash@example.com")
    seed(repo, user_id_for(repo, "dash@example.com"))
    body = client.get("/dashboard", headers=headers).json()
    assert body["totals"] == {
        "total": 4,
        "completed": 2,
        "pending": 2,
        "overdue": 1,
        "active_executions": 1,
    }
    assert len(body["weekly_progress"]) == 7
    assert body["weekly_progress"][-1]["completed"] == 1
    assert body["weekly_progress"][-4]["completed"] == 1
    assert {execution["execution_id"] for execution in body["recent_executions"]} == {"run", "done"}
    assert {flag["code"] for flag in body["flags"]} == {"overdue"}


def test_history_filters_by_date_and_status(build_client) -> None:  # type: ignore[no-untyped-def]
    client, repo = build_client()
    headers = sign_up(client, "history@example.com")
    days = seed(repo, user_id_for(repo, "history@example.com"))

    today_only = client.get("/history", params={"from": days["today"], "to": days["today"]}, headers=headers).json()
    assert [task["task_id"] for task in today_only["completed_tasks"]] == ["2" * 32]
    assert [entry["reason"] for entry in today_only["log_entries"]] == ["Verified."]

    pending = client.get("/history", params={"status": "Pending"}, headers=headers).json()
    assert pending["completed_tasks"] == []
    assert [entry["reason"] for entry in pending["log_entries"]] == ["Reset."]

    everything = client.get("/history", headers=headers).json()
    assert len(everything["completed_tasks"]) == 2
    assert len(everything["log_entries"]) == 2


def test_history_rejects_reversed_range(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "range@example.com")
    response = client.get("/history", params={"from": "2026-03-10", "to": "2026-03-01"}, headers=headers)
    assert response.status_code == 422


def test_other_users_records_are_not_counted(build_client) -> None:  # type: ignore[no-untyped-def]
    client, repo = build_client()
    sign_up(client, "owner-dash@example.com")
    seed(repo, user_id_for(repo, "owner-dash@example.com"))
    other = sign_up(client, "viewer-dash@example.com")
    body = client.get("/dashboard", headers=other).json()
    assert body["totals"]["total"] == 0
    assert client.get("/history", headers=other).json() == {"completed_tasks": [], "log_entries": []}
