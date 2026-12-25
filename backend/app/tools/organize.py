"""Tool `organize_task_list`: sets `display_position` on a set of tasks, in one bulk write.

Bulk changes need approval. The tool re-reads every task after the write and checks the
positions before it reports success.
"""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.errors import ToolError
from app.storage.base import Change, task_gsi1
from app.tools.paths import HEX_ID_PATTERN
from app.tools.registry import ToolContext, ToolResult, ToolSpec

MAX_TASKS = 50
PRIORITY_RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
MISSING_TASK_MESSAGE = "A task in the list was not found."
VERIFY_FAILED_MESSAGE = "The new task order could not be verified."


class OrganizeTaskListArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    task_ids: list[str] = Field(min_length=1, max_length=MAX_TASKS)
    group_by: Literal["priority", "deadline"]
    order: Literal["asc", "desc"] = "asc"

    @field_validator("task_ids")
    @classmethod
    def _valid_unique_ids(cls, value: list[str]) -> list[str]:
        if any(not HEX_ID_PATTERN.fullmatch(task_id) for task_id in value):
            raise ValueError("Task IDs must be 32 hex characters.")
        if len(set(value)) != len(value):
            raise ValueError("Task IDs must be unique.")
        return value


def _sort_value(task: dict[str, Any], group_by: str) -> Any:
    if group_by == "priority":
        return PRIORITY_RANK.get(task.get("priority"), len(PRIORITY_RANK))
    return task.get("deadline")


def order_tasks(
    tasks: list[tuple[str, dict[str, Any]]],
    *,
    group_by: str,
    order: str,
) -> list[tuple[str, dict[str, Any]]]:
    """Sort tasks by priority or deadline. Tasks with no deadline always come last."""
    present = [item for item in tasks if _sort_value(item[1], group_by) is not None]
    missing = [item for item in tasks if _sort_value(item[1], group_by) is None]
    present.sort(key=lambda item: _sort_value(item[1], group_by), reverse=order == "desc")
    return present + missing


def _run(args: OrganizeTaskListArgs, ctx: ToolContext) -> ToolResult:
    loaded: list[tuple[str, dict[str, Any]]] = []
    for task_id in args.task_ids:
        task = ctx.repo.get_item(ctx.user_id, f"TASK#{task_id}")
        if task is None:
            # Other users' tasks are not visible here, so they count as missing.
            raise ToolError(MISSING_TASK_MESSAGE)
        loaded.append((task_id, task))
    ordered = order_tasks(loaded, group_by=args.group_by, order=args.order)
    now = datetime.now(timezone.utc).isoformat()
    changes = []
    for position, (task_id, task) in enumerate(ordered, start=1):
        attrs = {**task, "display_position": position, "updated_at": now}
        changes.append(
            Change(
                sk=f"TASK#{task_id}",
                expected_status=task["status"],
                attrs=attrs,
                gsi1=task_gsi1(ctx.user_id, attrs),
            )
        )
    ctx.repo.apply_changes(ctx.user_id, changes)
    for position, (task_id, _) in enumerate(ordered, start=1):
        stored = ctx.repo.get_item(ctx.user_id, f"TASK#{task_id}")
        if stored is None or stored.get("display_position") != position:
            raise ToolError(VERIFY_FAILED_MESSAGE)
    return ToolResult(output={"updated_count": len(ordered)})


ORGANIZE_TASK_LIST = ToolSpec(
    name="organize_task_list",
    description="Set the display order of several tasks by priority or deadline.",
    args_model=OrganizeTaskListArgs,
    requires_approval=True,
    run=_run,
)
