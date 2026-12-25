"""Procrastination signals (R8). Rules only, no model call (R8.4).

Each flag carries a `suggestion_key`. The frontend maps the key to a string in its i18n
files (design section 9). The English `suggestion` is the fallback for API clients.
"""

from datetime import date, datetime, timedelta
from typing import Any

from app.agents.priority import OPEN_TASK_STATUSES, days_left

POSTPONED_OFTEN_COUNT = 3
STALLED_AFTER = timedelta(days=7)
OVERLOADED_OPEN_TASKS = 20

SUGGESTIONS: dict[str, tuple[str, str]] = {
    "postponed_often": (
        "monitor.postponed_often",
        "You have moved this task several times. Break it into smaller steps, or give it a fixed time in your plan.",
    ),
    "overdue": (
        "monitor.overdue",
        "This task is past its deadline. Pick a new date, or write down the next small step.",
    ),
    "stalled": (
        "monitor.stalled",
        "No progress for a week. Start with a ten-minute first step.",
    ),
    "overloaded": (
        "monitor.overloaded",
        "You have many open tasks. Close or postpone a few, or split the list by priority.",
    ),
}


def is_open(task: dict[str, Any]) -> bool:
    return task.get("status") in OPEN_TASK_STATUSES


def task_flags(task: dict[str, Any], today: date, now: datetime) -> list[str]:
    """Flag codes that apply to one task. Completed tasks have none."""
    if not is_open(task):
        return []
    flags: list[str] = []
    if int(task.get("postpone_count") or 0) >= POSTPONED_OFTEN_COUNT:
        flags.append("postponed_often")
    days = days_left(task, today)
    if days is not None and days < 0:
        flags.append("overdue")
    created = datetime.fromisoformat(str(task["created_at"]))
    if now - created >= STALLED_AFTER and task.get("updated_at") == task.get("created_at"):
        flags.append("stalled")
    return flags


def account_flags(tasks: list[dict[str, Any]]) -> list[str]:
    """Account-level flag codes. Overloaded when open tasks exceed the limit (R8.2)."""
    open_count = sum(1 for task in tasks if is_open(task))
    return ["overloaded"] if open_count > OVERLOADED_OPEN_TASKS else []


def _flag_view(code: str, task: dict[str, Any] | None) -> dict[str, Any]:
    key, text = SUGGESTIONS[code]
    return {
        "code": code,
        "task_id": task["task_id"] if task is not None else None,
        "title": task.get("title") if task is not None else None,
        "suggestion_key": key,
        "suggestion": text,
    }


def build_flags(tasks: list[dict[str, Any]], today: date, now: datetime) -> list[dict[str, Any]]:
    """Every task flag and account flag, with its suggestion."""
    flags = [
        _flag_view(code, task)
        for task in tasks
        for code in task_flags(task, today, now)
    ]
    flags.extend(_flag_view(code, None) for code in account_flags(tasks))
    return flags
