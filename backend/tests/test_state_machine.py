"""Unit tests for the execution state machine and task selection (design section 5, R5.2)."""

import pytest

from app.agents.execution import (
    ALLOWED_TRANSITIONS,
    AWAITING_APPROVAL,
    COMPLETED,
    FAILED,
    PENDING,
    PLANNED,
    RUNNING,
    creation_change,
    is_allowed,
    select_next,
    transition_change,
)
from app.errors import InvalidTransition

STATUSES = (PENDING, PLANNED, AWAITING_APPROVAL, RUNNING, COMPLETED, FAILED)
ACTORS = ("agent", "user", "tool", "system")


def test_table_has_exactly_the_nine_design_transitions() -> None:
    assert len(ALLOWED_TRANSITIONS) == 9
    assert ALLOWED_TRANSITIONS[(PENDING, PLANNED)] == {"agent"}
    assert ALLOWED_TRANSITIONS[(AWAITING_APPROVAL, RUNNING)] == {"user"}
    assert ALLOWED_TRANSITIONS[(AWAITING_APPROVAL, FAILED)] == {"user"}
    assert ALLOWED_TRANSITIONS[(RUNNING, COMPLETED)] == {"tool"}
    assert ALLOWED_TRANSITIONS[(RUNNING, FAILED)] == {"tool", "system"}


@pytest.mark.parametrize("current", STATUSES)
@pytest.mark.parametrize("target", STATUSES)
@pytest.mark.parametrize("actor", ACTORS)
def test_every_pair_and_actor_follows_the_table(current: str, target: str, actor: str) -> None:
    listed = actor in ALLOWED_TRANSITIONS.get((current, target), frozenset())
    # Planned to Running needs a read-only tool, so it is never allowed by default.
    expected = listed and not (current == PLANNED and target == RUNNING)
    assert is_allowed(current, target, actor) is expected


@pytest.mark.parametrize("actor", ACTORS)
def test_planned_to_running_is_allowed_only_for_read_only_tools(actor: str) -> None:
    assert is_allowed(PLANNED, RUNNING, actor, read_only=True) is (actor == "agent")
    assert is_allowed(PLANNED, RUNNING, actor, read_only=False) is False


@pytest.mark.parametrize("status", [COMPLETED, FAILED])
def test_terminal_statuses_have_no_outgoing_transitions(status: str) -> None:
    for target in STATUSES:
        for actor in ACTORS:
            assert is_allowed(status, target, actor, read_only=True) is False


def test_transition_change_builds_status_and_log_together() -> None:
    record = {"execution_id": "e1", "status": AWAITING_APPROVAL, "batch_id": "b1"}

    change = transition_change(
        sk="EXEC#e1",
        entity_id="e1",
        record=record,
        to_status=RUNNING,
        actor="user",
        now="2026-01-01T00:00:00+00:00",
        reason="Approved in batch.",
    )

    assert change.sk == "EXEC#e1"
    assert change.expected_status == AWAITING_APPROVAL
    assert change.attrs["status"] == RUNNING
    assert change.attrs["batch_id"] == "b1"
    assert change.log_sk is not None and change.log_sk.startswith("LOG#e1#2026-01-01T00:00:00+00:00#")
    assert change.log_attrs == {
        "from_status": AWAITING_APPROVAL,
        "to_status": RUNNING,
        "actor": "user",
        "reason": "Approved in batch.",
        "ts": "2026-01-01T00:00:00+00:00",
    }


def test_transition_change_rejects_a_disallowed_move() -> None:
    with pytest.raises(InvalidTransition):
        transition_change(
            sk="EXEC#e1",
            entity_id="e1",
            record={"status": PENDING},
            to_status=COMPLETED,
            actor="tool",
            now="t",
        )


def test_transition_change_rejects_planned_to_running_without_read_only() -> None:
    with pytest.raises(InvalidTransition):
        transition_change(
            sk="EXEC#e1",
            entity_id="e1",
            record={"status": PLANNED},
            to_status=RUNNING,
            actor="agent",
            now="t",
            read_only=False,
        )


def test_creation_change_requires_no_existing_record() -> None:
    change = creation_change(
        sk="EXEC#e1",
        entity_id="e1",
        attrs={"status": PENDING},
        actor="user",
        now="t",
    )

    assert change.expected_status is None
    assert change.log_attrs is not None
    assert change.log_attrs["from_status"] is None
    assert change.log_attrs["to_status"] == PENDING


def _task(task_id: str, **fields: object) -> dict[str, object]:
    base: dict[str, object] = {
        "task_id": task_id,
        "status": "Pending",
        "priority": "medium",
        "deadline": None,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    base.update(fields)
    return base


def test_select_next_orders_by_priority_then_deadline() -> None:
    tasks = [
        _task("low", priority="low", deadline="2026-01-01"),
        _task("high-late", priority="high", deadline="2026-02-01"),
        _task("high-soon", priority="high", deadline="2026-01-05"),
        _task("medium-none", priority="medium"),
    ]

    assert select_next(tasks, set(), limit=10) == ["high-soon", "high-late", "medium-none", "low"]


def test_select_next_skips_open_completed_and_failed_tasks_and_respects_limit() -> None:
    tasks = [
        _task("busy"),
        _task("done", status="Completed"),
        _task("planned", status="Planned"),
        _task("free"),
    ]

    assert select_next(tasks, {"busy"}, limit=1) == ["planned"]
    assert select_next(tasks, {"busy"}, limit=10) == ["planned", "free"]
