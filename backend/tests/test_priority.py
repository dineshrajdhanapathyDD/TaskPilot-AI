from datetime import date, timedelta
from typing import Any

import pytest

from app.agents.priority import (
    NOTE_105B_FAILED,
    NOTE_DISABLED,
    NOTE_FAILED,
    NOTE_NO_CLIENT,
    NOTE_UNSURE,
    decide_priorities,
    refresh_priorities,
    rule_priority,
)
from app.errors import SarvamError
from app.storage.memory import MemoryRepository
from support import FakeClient, batch_reply

TODAY = date(2026, 3, 10)
NOW_ISO = "2026-03-10T09:00:00+00:00"
USER = "user-1"
TASK_A = "a" * 32
TASK_B = "b" * 32


def task(
    task_id: str,
    *,
    days: int | None = None,
    minutes: int = 30,
    priority: str = "medium",
    status: str = "Pending",
    override: bool = False,
) -> dict[str, Any]:
    deadline = None if days is None else (TODAY + timedelta(days=days)).isoformat()
    return {
        "task_id": task_id,
        "goal_id": "goal",
        "title": f"Task {task_id[:3]}",
        "description": "",
        "deadline": deadline,
        "estimated_minutes": minutes,
        "priority": priority,
        "priority_override": override,
        "status": status,
        "postpone_count": 0,
        "created_at": NOW_ISO,
        "updated_at": NOW_ISO,
    }


def confident(choice: str) -> tuple[str, dict[str, float]]:
    probabilities = {"urgent": 0.02, "high": 0.02, "medium": 0.02, "low": 0.02}
    probabilities[choice] = 0.94
    return choice, probabilities


def unsure(choice: str) -> tuple[str, dict[str, float]]:
    probabilities = {"urgent": 0.1, "high": 0.1, "medium": 0.1, "low": 0.1}
    probabilities[choice] = 0.6
    return choice, probabilities


@pytest.mark.parametrize(
    ("days", "minutes", "expected"),
    [
        (-2, 30, "urgent"),
        (0, 30, "urgent"),
        (1, 30, "urgent"),
        (3, 30, "high"),
        (7, 200, "high"),
        (7, 30, "medium"),
        (10, 30, "medium"),
        (15, 30, "low"),
        (None, 30, "low"),
        (None, 60, "medium"),
    ],
)
def test_rule_priority_thresholds(days: int | None, minutes: int, expected: str) -> None:
    assert rule_priority(task(TASK_A, days=days, minutes=minutes), TODAY) == expected


def test_confident_prism_answers_need_no_fallback() -> None:
    client = FakeClient(decision={TASK_A: confident("high"), TASK_B: confident("low")})
    decisions = decide_priorities(
        tasks=[task(TASK_A), task(TASK_B)],
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=True,
        model="sarvam-105b",
    )
    assert decisions == {TASK_A: ("high", None), TASK_B: ("low", None)}
    assert client.decide_calls == 1
    assert client.chat_calls == 0


def test_unsure_prism_answer_goes_to_105b_with_note() -> None:
    client = FakeClient(
        decision={TASK_A: confident("high"), TASK_B: unsure("low")},
        chat_replies=[batch_reply((TASK_B, "medium"))],
    )
    decisions = decide_priorities(
        tasks=[task(TASK_A), task(TASK_B)],
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=True,
        model="sarvam-105b",
    )
    assert decisions == {TASK_A: ("high", None), TASK_B: ("medium", NOTE_UNSURE)}
    assert client.chat_calls == 1


def test_disabled_prism_is_not_called_and_105b_scores_all() -> None:
    client = FakeClient(chat_replies=[batch_reply((TASK_A, "urgent"), (TASK_B, "low"))])
    decisions = decide_priorities(
        tasks=[task(TASK_A), task(TASK_B)],
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=False,
        model="sarvam-105b",
    )
    assert decisions == {TASK_A: ("urgent", NOTE_DISABLED), TASK_B: ("low", NOTE_DISABLED)}
    assert client.decide_calls == 0


def test_prism_failure_falls_back_to_105b() -> None:
    client = FakeClient(decide_error=True, chat_replies=[batch_reply((TASK_A, "high"), (TASK_B, "low"))])
    decisions = decide_priorities(
        tasks=[task(TASK_A), task(TASK_B)],
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=True,
        model="sarvam-105b",
    )
    assert decisions[TASK_A] == ("high", NOTE_FAILED)
    assert decisions[TASK_B] == ("low", NOTE_FAILED)


def test_without_a_client_the_rules_decide_and_say_so() -> None:
    decisions = decide_priorities(
        tasks=[task(TASK_A, days=0)],
        today=TODAY,
        client=None,
        prism_enabled=True,
        model="sarvam-105b",
    )
    assert decisions == {TASK_A: ("urgent", NOTE_NO_CLIENT)}


def test_105b_failure_keeps_the_rule_score() -> None:
    client = FakeClient(decide_error=True, chat_replies=[SarvamError()])
    decisions = decide_priorities(
        tasks=[task(TASK_A, days=0)],
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=True,
        model="sarvam-105b",
    )
    assert decisions == {TASK_A: ("urgent", NOTE_105B_FAILED)}


def seed(repo: MemoryRepository, record: dict[str, Any]) -> None:
    repo.put_item(USER, f"TASK#{record['task_id']}", record)


def test_refresh_writes_fallback_log_and_new_priority() -> None:
    repo = MemoryRepository()
    seed(repo, task(TASK_A, days=0))
    client = FakeClient(chat_replies=[batch_reply((TASK_A, "high"))])
    priorities = refresh_priorities(
        repo=repo,
        user_id=USER,
        tasks=[repo.get_item(USER, f"TASK#{TASK_A}")],  # type: ignore[list-item]
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=False,
        model="sarvam-105b",
    )
    assert priorities == {TASK_A: "high"}
    stored = repo.get_item(USER, f"TASK#{TASK_A}")
    assert stored is not None and stored["priority"] == "high"
    logs = repo.query_items(USER, "LOG#")
    assert [entry["reason"] for entry in logs] == [NOTE_DISABLED]


def test_override_is_never_rescored() -> None:
    repo = MemoryRepository()
    seed(repo, task(TASK_A, days=0, priority="low", override=True))
    client = FakeClient()
    priorities = refresh_priorities(
        repo=repo,
        user_id=USER,
        tasks=[repo.get_item(USER, f"TASK#{TASK_A}")],  # type: ignore[list-item]
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=True,
        model="sarvam-105b",
    )
    assert priorities == {TASK_A: "low"}
    assert client.decide_calls == 0
    assert client.chat_calls == 0
    stored = repo.get_item(USER, f"TASK#{TASK_A}")
    assert stored is not None and stored["priority"] == "low" and stored["priority_override"] is True


def test_completed_tasks_are_not_scored() -> None:
    repo = MemoryRepository()
    seed(repo, task(TASK_A, days=0, priority="low", status="Completed"))
    client = FakeClient()
    priorities = refresh_priorities(
        repo=repo,
        user_id=USER,
        tasks=[repo.get_item(USER, f"TASK#{TASK_A}")],  # type: ignore[list-item]
        today=TODAY,
        client=client,  # type: ignore[arg-type]
        prism_enabled=True,
        model="sarvam-105b",
    )
    assert priorities == {TASK_A: "low"}
    assert client.decide_calls == 0
    assert client.chat_calls == 0
