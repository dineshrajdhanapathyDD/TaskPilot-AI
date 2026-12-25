import json
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from app.sarvam.client import SarvamClient
from app.storage.base import Repository
from support import sign_up

DEMO_TEXT = (
    "I have three things to finish today: prepare for my AWS exam, write my project "
    "documentation and organize my study schedule."
)
DEMO_TITLES = [
    "Prepare for AWS exam",
    "Write project documentation",
    "Organize study schedule",
]
SarvamBuilder = Callable[..., tuple[SarvamClient, list[httpx.Request]]]
ClientBuilder = Callable[..., tuple[TestClient, Repository]]


def _intake_payload(text: str = DEMO_TEXT) -> dict[str, str]:
    return {"text": text}


def _task_records(repo: Repository, user_id: str) -> list[dict]:
    return repo.query_items(user_id, "TASK#")


def test_intake_returns_draft_tasks_from_demo_sentence(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:

    sarvam, seen = scripted_sarvam("intake_demo.json")
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/intake/text", json=_intake_payload(), headers=headers)

    assert response.status_code == 200
    assert [task["title"] for task in response.json()["tasks"]] == DEMO_TITLES
    assert len(seen) == 1
    sent = json.loads(seen[0].content)
    assert sent["model"] == "sarvam-105b"
    assert DEMO_TEXT in sent["messages"][1]["content"]
    # Intake only drafts. Nothing is stored until /intake/save.
    user_id = repo.get_user_by_email("ana@example.com").user_id  # type: ignore[union-attr]
    assert _task_records(repo, user_id) == []


def test_schema_failure_is_retried_once_and_then_succeeds(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:

    sarvam, seen = scripted_sarvam(
        "intake_bad_schema.json",
        "intake_demo.json",
    )
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/intake/text", json=_intake_payload(), headers=headers)

    assert response.status_code == 200
    assert len(seen) == 2
    assert len(response.json()["tasks"]) == 3


def test_two_schema_failures_return_error_and_save_nothing(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:

    sarvam, seen = scripted_sarvam("intake_bad_schema.json")
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/intake/text", json=_intake_payload(), headers=headers)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_error"
    assert len(seen) == 2
    user_id = repo.get_user_by_email("ana@example.com").user_id  # type: ignore[union-attr]
    assert repo.query_items(user_id, "GOAL#") == []
    assert _task_records(repo, user_id) == []


def test_text_over_2000_characters_is_rejected_before_sarvam_is_called(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:

    sarvam, seen = scripted_sarvam("intake_demo.json")
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/intake/text", json=_intake_payload("a" * 2001), headers=headers)

    assert response.status_code == 422
    assert seen == []


@pytest.mark.parametrize("text", ["", "   "])
def test_blank_text_is_rejected(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    text: str,
) -> None:

    sarvam, seen = scripted_sarvam("intake_demo.json")
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/intake/text", json=_intake_payload(text), headers=headers)

    assert response.status_code == 422
    assert seen == []


def test_intake_requires_sign_in(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:

    sarvam, seen = scripted_sarvam("intake_demo.json")
    client, _ = build_client(sarvam)

    response = client.post("/intake/text", json=_intake_payload())

    assert response.status_code == 401
    assert seen == []


def test_intake_without_configured_key_returns_sarvam_error(build_client: ClientBuilder) -> None:
    client, _ = build_client(None)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/intake/text", json=_intake_payload(), headers=headers)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_error"


def test_intake_is_limited_to_20_calls_per_user_per_minute(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:

    sarvam, seen = scripted_sarvam("intake_demo.json")
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")

    statuses = [
        client.post("/intake/text", json=_intake_payload(), headers=headers).status_code
        for _ in range(21)
    ]

    assert statuses[:20] == [200] * 20
    assert statuses[20] == 429
    assert len(seen) == 20


def test_save_stores_goal_and_tasks_with_open_status(build_client: ClientBuilder) -> None:
    client, repo = build_client(None)
    headers = sign_up(client, "ana@example.com")
    body = {
        "goal_title": "Prepare for AWS exam",
        "raw_input": DEMO_TEXT,
        "tasks": [
            {
                "title": "Prepare for AWS exam",
                "description": "Practice questions.",
                "deadline": "2025-12-30",
                "estimated_minutes": 120,
            },
            {"title": "Organize study schedule", "estimated_minutes": 30},
        ],
    }

    response = client.post("/intake/save", json=body, headers=headers)

    assert response.status_code == 201
    saved = response.json()
    assert len(saved["tasks"]) == 2
    user_id = repo.get_user_by_email("ana@example.com").user_id  # type: ignore[union-attr]
    goal = repo.get_item(user_id, f"GOAL#{saved['goal_id']}")
    assert goal is not None
    assert goal["title"] == "Prepare for AWS exam"
    assert goal["status"] == "Active"
    stored = _task_records(repo, user_id)
    # Task SKs are random IDs, so the stored order is not the saved order. Match by title.
    by_title = {task["title"]: task for task in stored}
    assert sorted(by_title) == sorted(["Prepare for AWS exam", "Organize study schedule"])
    assert all(task["status"] == "Pending" for task in stored)
    assert by_title["Prepare for AWS exam"]["deadline"] == "2025-12-30"
    assert by_title["Organize study schedule"]["deadline"] is None
    assert all(task["goal_id"] == saved["goal_id"] for task in stored)
    assert {task["task_id"] for task in stored} == {task["task_id"] for task in saved["tasks"]}
    open_tasks = repo.query_gsi1(f"USER#{user_id}#STATUS#Pending")
    assert len(open_tasks) == 2


@pytest.mark.parametrize(
    "body",
    [
        {"goal_title": "Goal", "tasks": []},
        {"goal_title": "Goal", "tasks": [{"title": "T", "estimated_minutes": 0}]},
        {"goal_title": "Goal", "tasks": [{"title": "T", "estimated_minutes": 30, "status": "Done"}]},
        {"goal_title": "", "tasks": [{"title": "T", "estimated_minutes": 30}]},
        {"goal_title": "Goal", "tasks": [{"title": "T", "estimated_minutes": 30}], "owner": "x"},
    ],
)
def test_save_rejects_invalid_bodies_and_stores_nothing(
    build_client: ClientBuilder,
    body: dict,
) -> None:
    client, repo = build_client(None)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/intake/save", json=body, headers=headers)

    assert response.status_code == 422
    user_id = repo.get_user_by_email("ana@example.com").user_id  # type: ignore[union-attr]
    assert repo.query_items(user_id, "GOAL#") == []
    assert _task_records(repo, user_id) == []
