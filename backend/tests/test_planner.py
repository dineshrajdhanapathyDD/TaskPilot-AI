from typing import Any

from fastapi.testclient import TestClient

from app.agents.planner import order_candidates, pack_day, score_task
from support import FakeClient, batch_reply, sign_up
from app.errors import SarvamError
from datetime import date

PLAN_DAY = "2026-03-11"


def save_tasks(client: TestClient, headers: dict[str, str], minutes: list[int]) -> list[str]:
    body = {
        "goal_title": "Week goal",
        "raw_input": "",
        "tasks": [
            {"title": f"Task {index}", "description": "", "estimated_minutes": value}
            for index, value in enumerate(minutes)
        ],
    }
    response = client.post("/intake/save", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return [item["task_id"] for item in response.json()["tasks"]]


def set_client(test_client: TestClient, sarvam: Any) -> None:
    test_client.app.state.sarvam = sarvam  # type: ignore[attr-defined]


def test_pack_day_never_exceeds_minutes_and_moves_the_rest() -> None:
    ordered = [
        {"task_id": "t1", "estimated_minutes": 60},
        {"task_id": "t2", "estimated_minutes": 50},
        {"task_id": "t3", "estimated_minutes": 40},
    ]
    scheduled, moved = pack_day(ordered, 100)
    assert [t["task_id"] for t in scheduled] == ["t1", "t3"]
    assert [t["task_id"] for t in moved] == ["t2"]
    assert sum(t["estimated_minutes"] for t in scheduled) <= 100


def test_score_orders_priority_first_then_urgency() -> None:
    today = date(2026, 3, 10)
    base = {"status": "Pending", "created_at": "2026-03-01T00:00:00+00:00"}
    urgent = {**base, "task_id": "u", "priority": "urgent", "deadline": None}
    low_soon = {**base, "task_id": "l", "priority": "low", "deadline": "2026-03-11"}
    medium_far = {**base, "task_id": "m", "priority": "medium", "deadline": "2026-04-30"}
    assert score_task(low_soon, today) == 10 + 6  # weight plus urgency for one day left
    assert order_candidates([low_soon, medium_far, urgent], today) == [urgent, medium_far, low_soon]


def test_generate_packs_within_available_minutes(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "pack@example.com")
    save_tasks(client, headers, [60, 50, 40])
    response = client.post(f"/planner/{PLAN_DAY}/generate", json={"available_minutes": 100}, headers=headers)
    assert response.status_code == 201, response.text
    plan = response.json()
    assert sum(item["minutes"] for item in plan["items"]) <= 100
    assert len(plan["items"]) + len(plan["moved"]) == 3
    assert plan["status"] == "Planned"
    assert plan["approved_at"] is None
    assert all(item["reason"] == "No deadline. Priority: medium." for item in plan["items"])


def test_model_priorities_and_reasons_are_used(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "model@example.com")
    ids = save_tasks(client, headers, [30, 30])
    fake = FakeClient(
        chat_replies=[
            batch_reply((ids[0], "urgent"), (ids[1], "low")),
            {"reasons": [{"task_id": ids[0], "reason": "Ship it today."}, {"task_id": ids[1], "reason": "Small."}]},
        ]
    )
    set_client(client, fake)
    plan = client.post(f"/planner/{PLAN_DAY}/generate", json={"available_minutes": 60}, headers=headers).json()
    reasons = {item["task_id"]: item["reason"] for item in plan["items"]}
    assert reasons == {ids[0]: "Ship it today.", ids[1]: "Small."}
    assert fake.chat_calls == 2


def test_reason_call_failure_keeps_rule_reasons(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "reasons@example.com")
    ids = save_tasks(client, headers, [30])
    fake = FakeClient(chat_replies=[batch_reply((ids[0], "high")), SarvamError()])
    set_client(client, fake)
    plan = client.post(f"/planner/{PLAN_DAY}/generate", json={"available_minutes": 60}, headers=headers).json()
    assert plan["items"][0]["reason"] == "No deadline. Priority: high."
    assert fake.chat_calls == 2


def test_edit_approve_and_lock(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "edit@example.com")
    ids = save_tasks(client, headers, [30, 40])
    client.post(f"/planner/{PLAN_DAY}/generate", json={"available_minutes": 120}, headers=headers)

    too_long = client.put(
        f"/planner/{PLAN_DAY}",
        json={"items": [{"task_id": ids[0], "minutes": 90}, {"task_id": ids[1], "minutes": 60}]},
        headers=headers,
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "validation_error"

    edited = client.put(f"/planner/{PLAN_DAY}", json={"items": [{"task_id": ids[1], "minutes": 40}]}, headers=headers)
    assert edited.status_code == 200, edited.text
    assert [item["task_id"] for item in edited.json()["items"]] == [ids[1]]
    assert [item["task_id"] for item in edited.json()["moved"]] == [ids[0]]

    approved = client.post(f"/planner/{PLAN_DAY}/approve", headers=headers)
    assert approved.status_code == 200
    assert approved.json()["status"] == "Approved"
    assert approved.json()["approved_at"]

    assert client.post(f"/planner/{PLAN_DAY}/approve", headers=headers).status_code == 409
    assert client.post(f"/planner/{PLAN_DAY}/generate", json={}, headers=headers).status_code == 409
    assert client.put(f"/planner/{PLAN_DAY}", json={"items": []}, headers=headers).status_code == 409


def test_plan_and_tasks_are_private_to_their_owner(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    owner = sign_up(client, "owner@example.com")
    other = sign_up(client, "other@example.com")
    ids = save_tasks(client, owner, [30])
    client.post(f"/planner/{PLAN_DAY}/generate", json={"available_minutes": 60}, headers=owner)

    assert client.get(f"/planner/{PLAN_DAY}", headers=other).status_code == 404
    foreign = client.put(f"/planner/{PLAN_DAY}", json={"items": [{"task_id": ids[0], "minutes": 10}]}, headers=other)
    assert foreign.status_code == 404
    assert client.post(f"/planner/{PLAN_DAY}/approve", headers=other).status_code == 404


def test_bad_date_is_rejected(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "date@example.com")
    assert client.post("/planner/2026-13-45/generate", json={}, headers=headers).status_code == 422


def test_generate_uses_profile_minutes_by_default(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "profile@example.com")
    save_tasks(client, headers, [30])
    plan = client.post(f"/planner/{PLAN_DAY}/generate", json={}, headers=headers).json()
    assert plan["daily_minutes"] == 120
