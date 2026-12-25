"""Dashboard metrics and history (R10). Read-only over stored records."""

from datetime import date, datetime, timedelta
from typing import Any

from app.agents.execution import OPEN_STATUSES, list_executions
from app.agents.monitoring import build_flags
from app.agents.priority import OPEN_TASK_STATUSES, days_left
from app.errors import ValidationError
from app.storage.base import Repository

WEEK_DAYS = 7
RECENT_EXECUTIONS = 5
COMPLETED = "Completed"
LOG_PREFIX = "LOG#"


def _day_of(stamp: Any) -> str:
    """The YYYY-MM-DD part of an ISO timestamp."""
    return str(stamp or "")[:10]


def _in_range(day: str, start: date | None, end: date | None) -> bool:
    if not day:
        return False
    if start is not None and day < start.isoformat():
        return False
    if end is not None and day > end.isoformat():
        return False
    return True


def dashboard(
    repo: Repository,
    user_id: str,
    *,
    today: date,
    now: datetime,
) -> dict[str, Any]:
    tasks = repo.query_items(user_id, "TASK#")
    open_tasks = [task for task in tasks if task.get("status") in OPEN_TASK_STATUSES]
    completed = [task for task in tasks if task.get("status") == COMPLETED]
    overdue = [task for task in open_tasks if (days_left(task, today) or 0) < 0]
    executions = repo.query_items(user_id, "EXEC#")
    weekly = []
    for offset in range(WEEK_DAYS - 1, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        weekly.append(
            {
                "date": day,
                "completed": sum(1 for task in completed if _day_of(task.get("updated_at")) == day),
            }
        )
    return {
        "totals": {
            "total": len(tasks),
            "completed": len(completed),
            "pending": len(open_tasks),
            "overdue": len(overdue),
            "active_executions": sum(1 for item in executions if item["status"] in OPEN_STATUSES),
        },
        "weekly_progress": weekly,
        "recent_executions": list_executions(repo, user_id, None)[:RECENT_EXECUTIONS],
        "flags": build_flags(tasks, today, now),
    }


def history(
    repo: Repository,
    user_id: str,
    *,
    start: date | None,
    end: date | None,
    status: str | None,
) -> dict[str, Any]:
    """Completed tasks and every log entry, filtered by date (UTC day of the record) and by
    status. The status filter matches a task's status and a log entry's to_status."""
    if start is not None and end is not None and start > end:
        raise ValidationError("The start date must be on or before the end date.")
    tasks = [
        {
            "task_id": task["task_id"],
            "title": task.get("title"),
            "status": task.get("status"),
            "completed_at": task.get("updated_at"),
        }
        for task in repo.query_items(user_id, "TASK#")
        if task.get("status") == COMPLETED
        and _in_range(_day_of(task.get("updated_at")), start, end)
        and (status is None or task.get("status") == status)
    ]
    tasks.sort(key=lambda item: str(item["completed_at"]), reverse=True)
    logs = [
        {
            "ts": entry.get("ts"),
            "from_status": entry.get("from_status"),
            "to_status": entry.get("to_status"),
            "actor": entry.get("actor"),
            "reason": entry.get("reason"),
        }
        for entry in repo.query_items(user_id, LOG_PREFIX)
        if _in_range(_day_of(entry.get("ts")), start, end)
        and (status is None or entry.get("to_status") == status)
    ]
    logs.sort(key=lambda item: str(item["ts"]), reverse=True)
    return {"completed_tasks": tasks, "log_entries": logs}
