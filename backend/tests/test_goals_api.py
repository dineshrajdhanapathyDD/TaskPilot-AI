import json

from support import sign_up

SAVE_BODY = {
    "goal_title": "Prepare for AWS exam",
    "raw_input": "prepare for my AWS exam",
    "tasks": [{"title": "Prepare for AWS exam", "estimated_minutes": 120}],
}


def _save_goal(client, headers) -> str:
    response = client.post("/intake/save", json=SAVE_BODY, headers=headers)
    assert response.status_code == 201
    return response.json()["goal_id"]


def test_breakdown_returns_subtasks_and_stores_them_on_the_goal(
    scripted_sarvam, build_client
) -> None:
    sarvam, seen = scripted_sarvam("breakdown_ok.json")
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    goal_id = _save_goal(client, headers)

    response = client.post(f"/goals/{goal_id}/breakdown", headers=headers)

    assert response.status_code == 200
    plan = response.json()["plan"]
    assert len(plan) == 4
    assert all(item["estimated_minutes"] > 0 for item in plan)
    assert len(seen) == 1
    sent = json.loads(seen[0].content)
    assert sent["model"] == "sarvam-105b"
    assert "Prepare for AWS exam" in sent["messages"][1]["content"]
    user_id = repo.get_user_by_email("ana@example.com").user_id  # type: ignore[union-attr]
    stored = repo.get_item(user_id, f"GOAL#{goal_id}")
    assert stored is not None
    assert stored["plan"] == plan
    assert stored["title"] == "Prepare for AWS exam"


def test_regenerating_replaces_the_stored_plan(scripted_sarvam, build_client) -> None:
    sarvam, _ = scripted_sarvam("breakdown_ok.json")
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    goal_id = _save_goal(client, headers)

    client.post(f"/goals/{goal_id}/breakdown", headers=headers)
    response = client.post(f"/goals/{goal_id}/breakdown", headers=headers)

    assert response.status_code == 200
    user_id = repo.get_user_by_email("ana@example.com").user_id  # type: ignore[union-attr]
    stored = repo.get_item(user_id, f"GOAL#{goal_id}")
    assert stored is not None
    assert len(stored["plan"]) == 4


def test_too_many_subtasks_twice_returns_error_and_keeps_old_plan(
    scripted_sarvam, build_client
) -> None:
    sarvam, seen = scripted_sarvam("breakdown_too_many.json")
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    goal_id = _save_goal(client, headers)

    response = client.post(f"/goals/{goal_id}/breakdown", headers=headers)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_error"
    assert len(seen) == 2
    user_id = repo.get_user_by_email("ana@example.com").user_id  # type: ignore[union-attr]
    stored = repo.get_item(user_id, f"GOAL#{goal_id}")
    assert stored is not None
    assert "plan" not in stored


def test_another_users_goal_returns_404_without_calling_sarvam(
    scripted_sarvam, build_client
) -> None:
    sarvam, seen = scripted_sarvam("breakdown_ok.json")
    client, _ = build_client(sarvam)
    alice = sign_up(client, "alice@example.com")
    bob = sign_up(client, "bob@example.com")
    goal_id = _save_goal(client, alice)

    response = client.post(f"/goals/{goal_id}/breakdown", headers=bob)

    assert response.status_code == 404
    assert seen == []


def test_unknown_goal_returns_404(scripted_sarvam, build_client) -> None:
    sarvam, seen = scripted_sarvam("breakdown_ok.json")
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")

    response = client.post("/goals/no-such-goal/breakdown", headers=headers)

    assert response.status_code == 404
    assert seen == []


def test_breakdown_requires_sign_in(scripted_sarvam, build_client) -> None:
    sarvam, seen = scripted_sarvam("breakdown_ok.json")
    client, _ = build_client(sarvam)

    response = client.post("/goals/any/breakdown")

    assert response.status_code == 401
    assert seen == []
