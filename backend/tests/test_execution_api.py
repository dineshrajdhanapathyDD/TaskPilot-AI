"""Execution API tests against in-memory storage with Sarvam mocked (design sections 5 to 7).

Covers the approval gate, batch isolation, ownership, retries, verification, and the
transition log that each status change writes in the same transaction.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents import execution as execution_module
from app.errors import ToolError
from app.sarvam.client import SarvamClient
from app.storage.base import Repository
from app.tools import REGISTRY
from support import proposal_reply, sign_up

SarvamBuilder = Callable[..., tuple[SarvamClient, list[httpx.Request]]]
ClientBuilder = Callable[..., tuple[TestClient, Repository]]

CALENDAR_ARGS = {
    "title": "Study block",
    "start": "2026-01-02T09:00:00+05:30",
    "duration_minutes": 60,
}
DOCUMENT_ARGS = {
    "title": "Exam plan",
    "sections": [{"heading": "Week 1", "text": "Read the guide."}],
}


def _save_tasks(client: TestClient, headers: dict[str, str], titles: list[str]) -> list[str]:
    body = {
        "goal_title": "Exam prep",
        "tasks": [{"title": title, "estimated_minutes": 30} for title in titles],
    }
    response = client.post("/intake/save", json=body, headers=headers)
    assert response.status_code == 201
    return [task["task_id"] for task in response.json()["tasks"]]


def _user_id(repo: Repository, email: str) -> str:
    user = repo.get_user_by_email(email)
    assert user is not None
    return user.user_id


def _propose(client: TestClient, headers: dict[str, str], task_ids: list[str] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {} if task_ids is None else {"task_ids": task_ids}
    response = client.post("/executions", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _set_proposal(envelope: dict[str, Any], tool: str, args: dict[str, Any]) -> None:
    """Replace a scripted model reply in place. The mock serves the dict when it is called,
    so this works after the app has been built."""
    replacement = proposal_reply(tool, args)
    envelope["choices"] = replacement["choices"]


def _logged_transitions(repo: Repository, user_id: str) -> set[tuple[object, object]]:
    return {
        (entry.get("from_status"), entry.get("to_status"))
        for entry in repo.query_items(user_id, "LOG#")
    }


def test_calendar_proposal_waits_for_approval_and_writes_nothing(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    tmp_path: Path,
) -> None:
    sarvam, seen = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])

    body = _propose(client, headers, [task_id])

    assert body["batch_id"] is not None
    [execution] = body["executions"]
    assert execution["status"] == "Awaiting Approval"
    assert execution["tool"] == "create_calendar_event"
    assert execution["args"]["title"] == "Study block"
    assert execution["task_id"] == task_id
    assert not (tmp_path / "outputs").exists()
    prompt = json.loads(seen[0].content)["messages"][1]["content"]
    assert prompt.startswith("<task>") and "Prepare for AWS exam" in prompt


def test_approve_runs_the_tool_and_completes_after_verification(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    tmp_path: Path,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]

    response = client.post(f"/executions/batches/{batch_id}/approve", headers=headers)

    assert response.status_code == 200
    assert response.json()["status"] == "Approved"
    [execution] = response.json()["executions"]
    assert execution["status"] == "Completed"
    user_id = _user_id(repo, "ana@example.com")
    ics = tmp_path / "outputs" / user_id / execution["output"]["file_name"]
    text = ics.read_bytes().decode("utf-8")
    assert "BEGIN:VEVENT" in text and "DTSTART:20260102T033000Z" in text
    task = repo.get_item(user_id, f"TASK#{task_id}")
    assert task is not None and task["status"] == "Completed"
    transitions = _logged_transitions(repo, user_id)
    assert {
        (None, "Pending"),
        ("Pending", "Planned"),
        ("Planned", "Awaiting Approval"),
        ("Awaiting Approval", "Running"),
        ("Running", "Completed"),
    } <= transitions


def test_generate_document_writes_markdown_after_approval(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    tmp_path: Path,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("generate_document", DOCUMENT_ARGS))
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Write exam plan"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]

    response = client.post(f"/executions/batches/{batch_id}/approve", headers=headers)

    [execution] = response.json()["executions"]
    assert execution["status"] == "Completed"
    user_id = _user_id(repo, "ana@example.com")
    markdown = (tmp_path / "outputs" / user_id / execution["output"]["file_name"]).read_text(
        encoding="utf-8"
    )
    assert markdown.startswith("# Exam plan\n")


def test_reject_fails_the_batch_and_runs_nothing(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    tmp_path: Path,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]

    response = client.post(f"/executions/batches/{batch_id}/reject", headers=headers)

    assert response.status_code == 200
    assert response.json()["status"] == "Rejected"
    [execution] = response.json()["executions"]
    assert execution["status"] == "Failed"
    assert execution["error"] == "Rejected by user."
    user_id = _user_id(repo, "ana@example.com")
    task = repo.get_item(user_id, f"TASK#{task_id}")
    assert task is not None and task["status"] == "Pending"
    assert not (tmp_path / "outputs").exists()


def test_approving_or_rejecting_twice_is_an_invalid_transition(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]
    assert client.post(f"/executions/batches/{batch_id}/approve", headers=headers).status_code == 200

    again = client.post(f"/executions/batches/{batch_id}/approve", headers=headers)
    reject = client.post(f"/executions/batches/{batch_id}/reject", headers=headers)

    assert again.status_code == reject.status_code == 409
    assert again.json()["error"]["code"] == "invalid_transition"


def test_another_users_batch_is_not_found_and_stays_untouched(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    ana = sign_up(client, "ana@example.com")
    bob = sign_up(client, "bob@example.com")
    [task_id] = _save_tasks(client, ana, ["Prepare for AWS exam"])
    batch_id = _propose(client, ana, [task_id])["batch_id"]

    foreign_approve = client.post(f"/executions/batches/{batch_id}/approve", headers=bob)
    foreign_reject = client.post(f"/executions/batches/{batch_id}/reject", headers=bob)

    assert foreign_approve.status_code == foreign_reject.status_code == 404
    waiting = client.get("/executions?status=Awaiting%20Approval", headers=ana).json()
    assert len(waiting["executions"]) == 1


def test_approving_one_batch_does_not_start_another(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(
        proposal_reply("create_calendar_event", CALENDAR_ARGS),
        proposal_reply("generate_document", DOCUMENT_ARGS),
    )
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    first_task, second_task = _save_tasks(client, headers, ["Calendar task", "Document task"])
    first_batch = _propose(client, headers, [first_task])["batch_id"]
    second_batch = _propose(client, headers, [second_task])["batch_id"]
    assert first_batch != second_batch

    client.post(f"/executions/batches/{first_batch}/approve", headers=headers)

    waiting = client.get("/executions?status=Awaiting%20Approval", headers=headers).json()
    assert [item["batch_id"] for item in waiting["executions"]] == [second_batch]


def test_read_only_tool_runs_without_approval(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    draft_args = {"recipient_label": "Study group", "subject": "Meet", "body": "9 am?"}
    sarvam, _ = scripted_sarvam(proposal_reply("draft_message", draft_args))
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Reply to group"])

    body = _propose(client, headers, [task_id])

    assert body["batch_id"] is None
    [execution] = body["executions"]
    assert execution["status"] == "Completed"
    user_id = _user_id(repo, "ana@example.com")
    drafts = repo.query_items(user_id, "DRAFT#")
    assert len(drafts) == 1 and drafts[0]["status"] == "Draft"


def test_unknown_tool_fails_validation_without_a_batch(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("send_email", {"to": "x@example.com"}))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Email the team"])

    body = _propose(client, headers, [task_id])

    assert body["batch_id"] is None
    [execution] = body["executions"]
    assert execution["status"] == "Failed"
    assert execution["error"] == "The proposed tool is not available."


def test_invalid_arguments_fail_validation(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    bad_args = {**CALENDAR_ARGS, "duration_minutes": 0}
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", bad_args))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])

    body = _propose(client, headers, [task_id])

    [execution] = body["executions"]
    assert execution["status"] == "Failed"
    assert execution["error"] == "The proposed arguments are not valid for this tool."
    assert body["batch_id"] is None


def test_sarvam_schema_failure_saves_no_execution(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, seen = scripted_sarvam("intake_bad_schema.json")
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])

    response = client.post("/executions", json={"task_ids": [task_id]}, headers=headers)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_error"
    assert len(seen) == 2
    assert client.get("/executions", headers=headers).json() == {"executions": []}


def test_selection_without_task_ids_picks_open_tasks_into_one_batch(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    _save_tasks(client, headers, ["First", "Second"])

    body = _propose(client, headers)

    assert body["batch_id"] is not None
    assert len(body["executions"]) == 2
    assert {item["status"] for item in body["executions"]} == {"Awaiting Approval"}


def test_a_task_with_an_open_execution_cannot_get_another(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    _propose(client, headers, [task_id])

    again = client.post("/executions", json={"task_ids": [task_id]}, headers=headers)

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "invalid_transition"


def test_recoverable_io_error_is_retried_then_completes(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(execution_module, "RECOVERY_DELAYS", (0.0, 0.0, 0.0))
    original = REGISTRY["create_calendar_event"]
    calls = {"count": 0}

    def flaky(args: Any, ctx: Any) -> Any:
        calls["count"] += 1
        if calls["count"] <= 2:
            raise OSError("disk busy")
        return original.run(args, ctx)

    monkeypatch.setitem(REGISTRY, "create_calendar_event", replace(original, run=flaky))
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]

    response = client.post(f"/executions/batches/{batch_id}/approve", headers=headers)

    [execution] = response.json()["executions"]
    assert execution["status"] == "Completed"
    assert execution["retries"] == 2
    assert calls["count"] == 3


def test_retries_stop_after_three_and_the_execution_fails(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(execution_module, "RECOVERY_DELAYS", (0.0, 0.0, 0.0))
    original = REGISTRY["create_calendar_event"]
    calls = {"count": 0}

    def always_busy(args: Any, ctx: Any) -> Any:
        calls["count"] += 1
        raise OSError("disk busy")

    monkeypatch.setitem(REGISTRY, "create_calendar_event", replace(original, run=always_busy))
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]

    response = client.post(f"/executions/batches/{batch_id}/approve", headers=headers)

    [execution] = response.json()["executions"]
    assert execution["status"] == "Failed"
    assert execution["retries"] == 3
    assert execution["error"] == "The tool failed to complete."
    assert calls["count"] == 4


def test_a_failed_verification_is_never_completed(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = REGISTRY["create_calendar_event"]

    def unverified(args: Any, ctx: Any) -> Any:
        raise ToolError("The calendar file could not be verified.")

    monkeypatch.setitem(REGISTRY, "create_calendar_event", replace(original, run=unverified))
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]

    response = client.post(f"/executions/batches/{batch_id}/approve", headers=headers)

    [execution] = response.json()["executions"]
    assert execution["status"] == "Failed"
    assert execution["error"] == "The calendar file could not be verified."
    user_id = _user_id(repo, "ana@example.com")
    task = repo.get_item(user_id, f"TASK#{task_id}")
    assert task is not None and task["status"] == "Pending"


def test_organize_fails_when_the_list_names_another_users_task(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    envelope = proposal_reply("organize_task_list", {"task_ids": [], "group_by": "priority"})
    sarvam, _ = scripted_sarvam(envelope)
    client, repo = build_client(sarvam)
    ana = sign_up(client, "ana@example.com")
    bob = sign_up(client, "bob@example.com")
    [ana_task] = _save_tasks(client, ana, ["Ana task"])
    [bob_task] = _save_tasks(client, bob, ["Bob task"])
    _set_proposal(envelope, "organize_task_list", {"task_ids": [ana_task, bob_task], "group_by": "priority"})
    batch_id = _propose(client, ana, [ana_task])["batch_id"]

    response = client.post(f"/executions/batches/{batch_id}/approve", headers=ana)

    [execution] = response.json()["executions"]
    assert execution["status"] == "Failed"
    assert execution["error"] == "A task in the list was not found."
    bob_record = repo.get_item(_user_id(repo, "bob@example.com"), f"TASK#{bob_task}")
    assert bob_record is not None and "display_position" not in bob_record
    ana_record = repo.get_item(_user_id(repo, "ana@example.com"), f"TASK#{ana_task}")
    assert ana_record is not None and "display_position" not in ana_record


def test_calendar_title_with_path_tricks_stays_in_the_user_folder(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
    tmp_path: Path,
) -> None:
    hostile = {**CALENDAR_ARGS, "title": "../../../escape"}
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", hostile))
    client, repo = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])
    batch_id = _propose(client, headers, [task_id])["batch_id"]

    client.post(f"/executions/batches/{batch_id}/approve", headers=headers)

    user_id = _user_id(repo, "ana@example.com")
    written = [path for path in (tmp_path / "outputs").rglob("*") if path.is_file()]
    assert len(written) == 1
    assert written[0].parent.name == user_id
    assert not list(tmp_path.glob("escape*"))


def test_task_ids_are_validated_before_any_sarvam_call(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, seen = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    too_many = ["a" * 32] * 6

    for body in ({"task_ids": ["../x"]}, {"task_ids": too_many}, {"task_ids": []}):
        response = client.post("/executions", json=body, headers=headers)
        assert response.status_code == 422
    assert seen == []


def test_execution_routes_require_sign_in(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)

    assert client.post("/executions", json={}).status_code == 401
    assert client.get("/executions").status_code == 401
    assert client.post("/executions/batches/" + "a" * 32 + "/approve").status_code == 401


def test_proposals_without_a_configured_key_return_sarvam_error(build_client: ClientBuilder) -> None:
    client, _ = build_client(None)
    headers = sign_up(client, "ana@example.com")
    [task_id] = _save_tasks(client, headers, ["Prepare for AWS exam"])

    response = client.post("/executions", json={"task_ids": [task_id]}, headers=headers)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_error"


def test_execution_routes_are_limited_to_30_per_minute(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(proposal_reply("create_calendar_event", CALENDAR_ARGS))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    missing = "b" * 32

    statuses = [
        client.post(f"/executions/batches/{missing}/approve", headers=headers).status_code
        for _ in range(31)
    ]

    assert statuses[:30] == [404] * 30
    assert statuses[30] == 429


def test_list_filters_by_status_and_returns_newest_first(
    scripted_sarvam: SarvamBuilder,
    build_client: ClientBuilder,
) -> None:
    sarvam, _ = scripted_sarvam(
        proposal_reply("create_calendar_event", CALENDAR_ARGS),
        proposal_reply("create_calendar_event", CALENDAR_ARGS),
    )
    client, _ = build_client(sarvam)
    headers = sign_up(client, "ana@example.com")
    first, second = _save_tasks(client, headers, ["First", "Second"])
    batch = _propose(client, headers, [first])["batch_id"]
    _propose(client, headers, [second])
    client.post(f"/executions/batches/{batch}/reject", headers=headers)

    failed = client.get("/executions?status=Failed", headers=headers).json()["executions"]
    everything = client.get("/executions", headers=headers).json()["executions"]

    assert [item["status"] for item in failed] == ["Failed"]
    assert len(everything) == 2
    assert everything[0]["task_id"] == second
