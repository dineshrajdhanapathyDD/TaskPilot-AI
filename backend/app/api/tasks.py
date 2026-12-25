from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, model_validator

from app.api.deps import CurrentUser, current_user, get_repository, owned_item
from app.errors import InvalidTransition
from app.storage.base import Change, Repository, task_gsi1

router = APIRouter(prefix="/tasks", tags=["tasks"])

COMPLETED = "Completed"
COMPLETED_TASK_MESSAGE = "A completed task cannot be changed."


class TaskPatchRequest(BaseModel):
    """A manual priority override, a postpone, or both. A priority set here is kept; the
    automatic scorer does not replace it (R4.3)."""

    model_config = ConfigDict(extra="forbid")

    priority: Literal["urgent", "high", "medium", "low"] | None = None
    postpone: bool = False

    @model_validator(mode="after")
    def _needs_a_change(self) -> "TaskPatchRequest":
        if self.priority is None and not self.postpone:
            raise ValueError("Give a priority, a postpone, or both.")
        return self


@router.patch("/{task_id}")
def patch_task(
    task_id: str,
    body: TaskPatchRequest,
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    sk = f"TASK#{task_id}"
    task = owned_item(repo, user, sk)
    if task["status"] == COMPLETED:
        raise InvalidTransition(COMPLETED_TASK_MESSAGE)
    attrs: dict[str, Any] = {
        **task,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if body.priority is not None:
        attrs["priority"] = body.priority
        attrs["priority_override"] = True
    if body.postpone:
        attrs["postpone_count"] = int(task.get("postpone_count") or 0) + 1
    repo.apply_changes(
        user.user_id,
        [
            Change(
                sk=sk,
                expected_status=str(task["status"]),
                attrs=attrs,
                gsi1=task_gsi1(user.user_id, attrs),
            )
        ],
    )
    return attrs
