from datetime import datetime, timezone
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.agents.intent import (
    MAX_INTAKE_TASKS,
    MAX_TASK_TITLE,
    MAX_TEXT_FIELD,
    TaskDraft,
    extract_tasks,
)
from app.api.deps import (
    CurrentUser,
    current_user,
    get_app_settings,
    get_repository,
    get_sarvam,
    sarvam_user,
)
from app.config import Settings
from app.sarvam.client import SarvamClient
from app.storage.base import Repository

router = APIRouter(prefix="/intake", tags=["intake"])

MAX_SAVED_TASKS = 50
OPEN_STATUS = "Pending"


class IntakeTextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=MAX_TEXT_FIELD)


class IntakeDraftResponse(BaseModel):
    tasks: list[TaskDraft]


class SaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    goal_title: str = Field(min_length=1, max_length=MAX_TASK_TITLE)
    raw_input: str = Field(default="", max_length=MAX_TEXT_FIELD)
    tasks: list[TaskDraft] = Field(min_length=1, max_length=MAX_SAVED_TASKS)


@router.post("/text", response_model=IntakeDraftResponse)
def intake_text(
    body: IntakeTextRequest,
    user: Annotated[CurrentUser, Depends(sarvam_user)],
    sarvam: Annotated[SarvamClient, Depends(get_sarvam)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> IntakeDraftResponse:
    """Extract tasks from text. Returns a draft for review and saves nothing."""
    tasks = extract_tasks(
        sarvam,
        body.text,
        model=settings.sarvam_chat_model,
        today=datetime.now(timezone.utc).date(),
    )
    return IntakeDraftResponse(tasks=tasks)


@router.post("/save", status_code=201)
def intake_save(
    body: SaveRequest,
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    """Save the reviewed goal and its tasks."""
    now = datetime.now(timezone.utc).isoformat()
    goal_id = uuid4().hex
    repo.put_item(
        user.user_id,
        f"GOAL#{goal_id}",
        {
            "title": body.goal_title,
            "raw_input": body.raw_input,
            "status": "Active",
            "created_at": now,
        },
    )
    saved_tasks = []
    for draft in body.tasks:
        task_id = uuid4().hex
        deadline = draft.deadline.isoformat() if draft.deadline else None
        attrs: dict[str, Any] = {
            "task_id": task_id,
            "goal_id": goal_id,
            "title": draft.title,
            "description": draft.description,
            "status": OPEN_STATUS,
            "priority": "medium",
            "priority_override": False,
            "deadline": deadline,
            "estimated_minutes": draft.estimated_minutes,
            "postpone_count": 0,
            "created_at": now,
            "updated_at": now,
        }
        repo.put_item(
            user.user_id,
            f"TASK#{task_id}",
            attrs,
            gsi1=(f"USER#{user.user_id}#STATUS#{OPEN_STATUS}", deadline or now),
        )
        saved_tasks.append({"task_id": task_id, **attrs})
    return {"goal_id": goal_id, "tasks": saved_tasks}
