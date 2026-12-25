from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.agents.execution import (
    MAX_BATCH_TASKS,
    approve_batch,
    list_executions,
    reject_batch,
    start_executions,
)
from app.api.deps import (
    CurrentUser,
    current_user,
    execution_user,
    get_app_settings,
    get_repository,
    get_sarvam,
    sarvam_user,
)
from app.config import Settings
from app.sarvam.client import SarvamClient
from app.storage.base import Repository
from app.tools.paths import HEX_ID_PATTERN

router = APIRouter(prefix="/executions", tags=["executions"])

MAX_STATUS_FILTER_LENGTH = 30


class ExecutionCreateRequest(BaseModel):
    """Tasks to act on. Leave `task_ids` out to let the engine pick the next tasks."""

    model_config = ConfigDict(extra="forbid")

    task_ids: list[str] | None = Field(default=None)

    @field_validator("task_ids")
    @classmethod
    def _check_task_ids(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        if not 1 <= len(value) <= MAX_BATCH_TASKS:
            raise ValueError(f"Give between 1 and {MAX_BATCH_TASKS} task IDs.")
        if any(not HEX_ID_PATTERN.fullmatch(task_id) for task_id in value):
            raise ValueError("Task IDs must be 32 hex characters.")
        if len(set(value)) != len(value):
            raise ValueError("Task IDs must be unique.")
        return value


@router.post("", status_code=201)
def create_executions(
    body: ExecutionCreateRequest,
    user: Annotated[CurrentUser, Depends(sarvam_user)],
    _limited: Annotated[CurrentUser, Depends(execution_user)],
    repo: Annotated[Repository, Depends(get_repository)],
    sarvam: Annotated[SarvamClient, Depends(get_sarvam)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, Any]:
    """Propose one action per task. Read-only actions run now. Others wait in a batch for
    approval."""
    return start_executions(
        client=sarvam,
        repo=repo,
        user_id=user.user_id,
        model=settings.sarvam_chat_model,
        output_root=settings.output_root,
        task_ids=body.task_ids,
    )


@router.get("")
def get_executions(
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
    status: Annotated[str | None, Query(max_length=MAX_STATUS_FILTER_LENGTH)] = None,
) -> dict[str, Any]:
    return {"executions": list_executions(repo, user.user_id, status)}


@router.post("/batches/{batch_id}/approve")
def approve(
    batch_id: str,
    user: Annotated[CurrentUser, Depends(execution_user)],
    repo: Annotated[Repository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, Any]:
    return approve_batch(
        repo=repo,
        user_id=user.user_id,
        batch_id=batch_id,
        output_root=settings.output_root,
    )


@router.post("/batches/{batch_id}/reject")
def reject(
    batch_id: str,
    user: Annotated[CurrentUser, Depends(execution_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    return reject_batch(repo=repo, user_id=user.user_id, batch_id=batch_id)
