"""Tool behavior and verification (design section 6, R5.4, R5.5, R5.7)."""

from pathlib import Path
from uuid import uuid4

import pytest

from app.errors import ToolError
from app.storage.memory import MemoryRepository
from app.tools import REGISTRY, parse_tool_args
from app.tools.calendar_event import build_ics, escape_text, verify_ics
from app.tools.registry import ToolContext


def _ctx(output_root: Path, repo: MemoryRepository | None = None) -> tuple[ToolContext, str]:
    user_id = uuid4().hex
    return ToolContext(user_id=user_id, repo=repo or MemoryRepository(), output_root=output_root), user_id


def _run(name: str, args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    spec, parsed = parse_tool_args(name, args)
    return spec.run(parsed, ctx).output


def _read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def test_calendar_event_writes_an_ics_file_that_parses_back(tmp_path: Path) -> None:
    ctx, user_id = _ctx(tmp_path / "outputs")
    args = {
        "title": "Study, plan; review",
        "start": "2026-01-02T09:00:00+05:30",
        "duration_minutes": 45,
    }

    output = _run("create_calendar_event", args, ctx)

    path = tmp_path / "outputs" / user_id / str(output["file_name"])
    text = _read_text(path)
    assert text.startswith("BEGIN:VCALENDAR\r\n")
    assert "DTSTART:20260102T033000Z\r\n" in text
    assert "DTEND:20260102T041500Z\r\n" in text
    assert "SUMMARY:Study\\, plan\\; review\r\n" in text
    assert text.endswith("END:VCALENDAR\r\n")


def test_calendar_start_without_offset_is_read_as_utc(tmp_path: Path) -> None:
    ctx, user_id = _ctx(tmp_path / "outputs")

    output = _run(
        "create_calendar_event",
        {"title": "Call", "start": "2026-01-02T09:00:00", "duration_minutes": 30},
        ctx,
    )

    text = _read_text(tmp_path / "outputs" / user_id / str(output["file_name"]))
    assert "DTSTART:20260102T090000Z\r\n" in text


def test_long_summary_is_folded_to_75_octets() -> None:
    from datetime import datetime, timezone

    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    text = build_ics(
        uid="fixed@taskpilot.local",
        title="A" * 150,
        start=start,
        end=start,
        stamp=start,
    )

    physical = text.split("\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in physical)
    assert any(line.startswith(" ") for line in physical)


def test_verify_ics_rejects_a_changed_start() -> None:
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    end = start + timedelta(hours=1)
    text = build_ics(uid="u@taskpilot.local", title="Call", start=start, end=end, stamp=start)

    verify_ics(text, uid="u@taskpilot.local", title="Call", start=start, end=end)
    with pytest.raises(ToolError):
        verify_ics(
            text,
            uid="u@taskpilot.local",
            title="Call",
            start=start + timedelta(minutes=1),
            end=end,
        )
    with pytest.raises(ToolError):
        verify_ics("BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", uid="u", title="Call", start=start, end=end)


@pytest.mark.parametrize(
    ("raw", "escaped"),
    [
        ("a,b", "a\\,b"),
        ("a;b", "a\\;b"),
        ("a\\b", "a\\\\b"),
        ("line one\nline two", "line one\\nline two"),
    ],
)
def test_escape_text_follows_rfc_5545(raw: str, escaped: str) -> None:
    assert escape_text(raw) == escaped


def test_calendar_event_refuses_zero_duration(tmp_path: Path) -> None:
    with pytest.raises(ToolError):
        parse_tool_args(
            "create_calendar_event",
            {"title": "Call", "start": "2026-01-02T09:00:00Z", "duration_minutes": 0},
        )


def test_document_writes_markdown_with_every_section(tmp_path: Path) -> None:
    ctx, user_id = _ctx(tmp_path / "outputs")
    args = {
        "title": "AWS exam plan",
        "sections": [
            {"heading": "Week 1", "text": "Read the exam guide."},
            {"heading": "Week 2", "text": "Take two practice tests."},
        ],
    }

    output = _run("generate_document", args, ctx)

    text = _read_text(tmp_path / "outputs" / user_id / str(output["file_name"]))
    assert text.startswith("# AWS exam plan\n")
    assert "## Week 1\n\nRead the exam guide.\n" in text
    assert "## Week 2\n\nTake two practice tests.\n" in text


def test_document_heading_newlines_are_collapsed(tmp_path: Path) -> None:
    ctx, user_id = _ctx(tmp_path / "outputs")

    output = _run(
        "generate_document",
        {"title": "Notes", "sections": [{"heading": "Plan\nnow", "text": "x"}]},
        ctx,
    )

    text = _read_text(tmp_path / "outputs" / user_id / str(output["file_name"]))
    assert "## Plan now\n" in text


def _seed_task(repo: MemoryRepository, user_id: str, task_id: str, **fields: object) -> None:
    attrs: dict[str, object] = {
        "task_id": task_id,
        "title": f"Task {task_id[:4]}",
        "status": "Pending",
        "priority": "medium",
        "deadline": None,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    attrs.update(fields)
    repo.put_item(user_id, f"TASK#{task_id}", attrs)


def test_organize_sets_positions_by_priority(tmp_path: Path) -> None:
    repo = MemoryRepository()
    ctx, user_id = _ctx(tmp_path / "outputs", repo)
    low, high, medium = uuid4().hex, uuid4().hex, uuid4().hex
    _seed_task(repo, user_id, low, priority="low")
    _seed_task(repo, user_id, high, priority="high")
    _seed_task(repo, user_id, medium, priority="medium")

    output = _run(
        "organize_task_list",
        {"task_ids": [low, medium, high], "group_by": "priority"},
        ctx,
    )

    assert output == {"updated_count": 3}
    positions = {
        task_id: repo.get_item(user_id, f"TASK#{task_id}")["display_position"]  # type: ignore[index]
        for task_id in (low, medium, high)
    }
    assert positions == {high: 1, medium: 2, low: 3}


def test_organize_by_deadline_descending_keeps_undated_tasks_last(tmp_path: Path) -> None:
    repo = MemoryRepository()
    ctx, user_id = _ctx(tmp_path / "outputs", repo)
    early, late, undated = uuid4().hex, uuid4().hex, uuid4().hex
    _seed_task(repo, user_id, early, deadline="2026-01-05")
    _seed_task(repo, user_id, late, deadline="2026-02-01")
    _seed_task(repo, user_id, undated, deadline=None)

    _run(
        "organize_task_list",
        {"task_ids": [early, undated, late], "group_by": "deadline", "order": "desc"},
        ctx,
    )

    positions = {
        task_id: repo.get_item(user_id, f"TASK#{task_id}")["display_position"]  # type: ignore[index]
        for task_id in (early, late, undated)
    }
    assert positions == {late: 1, early: 2, undated: 3}


def test_organize_refuses_another_users_task_and_changes_nothing(tmp_path: Path) -> None:
    repo = MemoryRepository()
    ctx, user_id = _ctx(tmp_path / "outputs", repo)
    own, theirs = uuid4().hex, uuid4().hex
    _seed_task(repo, user_id, own)
    _seed_task(repo, "someone-else", theirs)

    with pytest.raises(ToolError):
        _run("organize_task_list", {"task_ids": [own, theirs], "group_by": "priority"}, ctx)

    assert "display_position" not in (repo.get_item(user_id, f"TASK#{own}") or {})


def test_organize_rejects_duplicate_and_malformed_ids() -> None:
    task_id = uuid4().hex
    with pytest.raises(ToolError):
        parse_tool_args("organize_task_list", {"task_ids": [task_id, task_id], "group_by": "priority"})
    with pytest.raises(ToolError):
        parse_tool_args("organize_task_list", {"task_ids": ["../x"], "group_by": "priority"})


def test_draft_message_is_stored_as_a_draft_and_nothing_is_sent(tmp_path: Path) -> None:
    repo = MemoryRepository()
    ctx, user_id = _ctx(tmp_path / "outputs", repo)

    output = _run(
        "draft_message",
        {"recipient_label": "Study group", "subject": "Hello", "body": "Meet at 9?"},
        ctx,
    )

    draft = repo.get_item(user_id, f"DRAFT#{output['draft_id']}")
    assert draft is not None
    assert draft["status"] == "Draft"
    assert draft["body"] == "Meet at 9?"
    assert REGISTRY["draft_message"].requires_approval is False
    assert not (tmp_path / "outputs").exists()


def test_every_tool_spec_is_registered_under_its_own_name() -> None:
    assert set(REGISTRY) == {
        "create_calendar_event",
        "generate_document",
        "organize_task_list",
        "draft_message",
    }
    assert all(spec.name == name for name, spec in REGISTRY.items())
    assert REGISTRY["create_calendar_event"].requires_approval is True
    assert REGISTRY["generate_document"].requires_approval is True
    assert REGISTRY["organize_task_list"].requires_approval is True


def test_unknown_tool_and_extra_fields_are_refused() -> None:
    with pytest.raises(ToolError):
        parse_tool_args("send_email", {})
    with pytest.raises(ToolError):
        parse_tool_args(
            "draft_message",
            {"recipient_label": "a", "subject": "b", "body": "c", "send": True},
        )
