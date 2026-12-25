"""Tool `create_calendar_event`: writes one event as an .ics file and parses it back.

The parser covers only the properties this tool writes. It is a check that the file is a
well-formed single-event calendar with the expected start, end and summary. Other
calendar features are not read.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.errors import ToolError
from app.tools.paths import new_file_name, output_file_path, user_output_dir
from app.tools.registry import ToolContext, ToolResult, ToolSpec

MAX_TITLE_LENGTH = 200
MAX_DURATION_MINUTES = 1440
ICS_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%SZ"
REQUIRED_PROPERTIES = ("UID", "DTSTAMP", "DTSTART", "DTEND", "SUMMARY")
VERIFY_FAILED_MESSAGE = "The calendar file could not be verified."


class CalendarEventArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    start: datetime
    duration_minutes: int = Field(ge=1, le=MAX_DURATION_MINUTES)

    @field_validator("start")
    @classmethod
    def _read_naive_start_as_utc(cls, value: datetime) -> datetime:
        # A start without an offset is read as UTC, so the file does not depend on the server.
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def escape_text(value: str) -> str:
    """Escape a text value for an iCalendar property (RFC 5545 3.3.11)."""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _fold(line: str) -> list[str]:
    """Fold a content line at 75 octets. Continuation lines start with one space."""
    parts: list[str] = []
    current = ""
    limit = 75
    for char in line:
        if len((current + char).encode("utf-8")) > limit:
            parts.append(current)
            current = char
            limit = 74
        else:
            current += char
    parts.append(current)
    return [parts[0], *(" " + part for part in parts[1:])]


def _format_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime(ICS_TIMESTAMP_FORMAT)


def build_ics(*, uid: str, title: str, start: datetime, end: datetime, stamp: datetime) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//TaskPilot AI//EN",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{_format_time(stamp)}",
        f"DTSTART:{_format_time(start)}",
        f"DTEND:{_format_time(end)}",
        f"SUMMARY:{escape_text(title)}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{folded}\r\n" for line in lines for folded in _fold(line))


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.split("\r\n"):
        if not raw:
            continue
        if raw.startswith(" ") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def verify_ics(text: str, *, uid: str, title: str, start: datetime, end: datetime) -> None:
    """Parse the written file and check its structure and values. Raises ToolError if any
    check fails."""
    lines = _unfold(text)
    if (
        not lines
        or lines[0] != "BEGIN:VCALENDAR"
        or lines[-1] != "END:VCALENDAR"
        or "BEGIN:VEVENT" not in lines
        or "END:VEVENT" not in lines
    ):
        raise ToolError(VERIFY_FAILED_MESSAGE)
    props: dict[str, str] = {}
    for line in lines:
        name, separator, value = line.partition(":")
        if separator:
            props.setdefault(name, value)
    if any(name not in props for name in REQUIRED_PROPERTIES):
        raise ToolError(VERIFY_FAILED_MESSAGE)
    expected = {
        "UID": uid,
        "DTSTART": _format_time(start),
        "DTEND": _format_time(end),
        "SUMMARY": escape_text(title),
    }
    if any(props[name] != value for name, value in expected.items()):
        raise ToolError(VERIFY_FAILED_MESSAGE)


def _run(args: CalendarEventArgs, ctx: ToolContext) -> ToolResult:
    start = args.start.astimezone(timezone.utc)
    end = start + timedelta(minutes=args.duration_minutes)
    uid = f"{uuid4().hex}@taskpilot.local"
    text = build_ics(
        uid=uid,
        title=args.title,
        start=start,
        end=end,
        stamp=datetime.now(timezone.utc),
    )
    user_dir = user_output_dir(ctx.output_root, ctx.user_id)
    file_name = new_file_name(args.title, "ics")
    path = output_file_path(user_dir, file_name)
    user_dir.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    verify_ics(
        path.read_bytes().decode("utf-8"),
        uid=uid,
        title=args.title,
        start=start,
        end=end,
    )
    return ToolResult(output={"file_name": file_name})


CALENDAR_EVENT = ToolSpec(
    name="create_calendar_event",
    description="Create a calendar event (.ics file) for a task at a start time.",
    args_model=CalendarEventArgs,
    requires_approval=True,
    run=_run,
)
