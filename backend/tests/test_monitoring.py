from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.agents.monitoring import account_flags, build_flags, task_flags

TODAY = date(2026, 3, 10)
NOW = datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc)
FRESH = (NOW - timedelta(days=1)).isoformat()
OLD = (NOW - timedelta(days=8)).isoformat()


def task(**changes: Any) -> dict[str, Any]:
    base = {
        "task_id": "t" * 32,
        "title": "Write notes",
        "status": "Pending",
        "priority": "medium",
        "deadline": None,
        "postpone_count": 0,
        "created_at": FRESH,
        "updated_at": FRESH,
    }
    return {**base, **changes}


def test_postponed_three_times_is_flagged_and_two_is_not() -> None:
    assert task_flags(task(postpone_count=3), TODAY, NOW) == ["postponed_often"]
    assert task_flags(task(postpone_count=2), TODAY, NOW) == []


def test_overdue_needs_a_past_deadline_on_an_open_task() -> None:
    assert task_flags(task(deadline="2026-03-09"), TODAY, NOW) == ["overdue"]
    assert task_flags(task(deadline="2026-03-10"), TODAY, NOW) == []
    assert task_flags(task(deadline="2026-03-09", status="Completed"), TODAY, NOW) == []


def test_stalled_needs_seven_days_with_no_update() -> None:
    assert task_flags(task(created_at=OLD, updated_at=OLD), TODAY, NOW) == ["stalled"]
    assert task_flags(task(created_at=OLD, updated_at=FRESH), TODAY, NOW) == []
    assert task_flags(task(created_at=FRESH, updated_at=FRESH), TODAY, NOW) == []


def test_overloaded_counts_open_tasks_above_twenty() -> None:
    open_tasks = [task(task_id=str(index) * 32) for index in range(21)]
    assert account_flags(open_tasks) == ["overloaded"]
    assert account_flags(open_tasks[:20]) == []
    done = [task(task_id=str(index) * 32, status="Completed") for index in range(25)]
    assert account_flags(done) == []


def test_every_flag_carries_a_suggestion_key() -> None:
    flags = build_flags([task(postpone_count=3, deadline="2026-03-01")], TODAY, NOW)
    assert {flag["code"] for flag in flags} == {"postponed_often", "overdue"}
    assert all(flag["suggestion_key"].startswith("monitor.") for flag in flags)
    assert all(flag["suggestion"] for flag in flags)
