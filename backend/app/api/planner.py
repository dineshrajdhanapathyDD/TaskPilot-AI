from datetime import date, datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.agents.planner import (
    DEFAULT_DAILY_MINUTES,
    MAX_DAILY_MINUTES,
    MAX_PLAN_ITEMS,
    approve_plan,
    edit_plan,
    generate_plan,
    get_plan,
    language_name,
)
from app.api.deps import (
    CurrentUser,
    current_user,
    get_app_settings,
    get_optional_sarvam,
    get_repository,
    sarvam_user,
)
from app.config import Settings
from app.errors import ValidationError
from app.sarvam.client import SarvamClient
from app.storage.base import Repository
from app.tools.paths import HEX_ID_PATTERN

router = APIRouter(prefix="/planner", tags=["planner"])


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available_minutes: int | None = Field(default=None, ge=1, le=MAX_DAILY_MINUTES)


class PlanEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    minutes: int = Field(ge=1, le=MAX_DAILY_MINUTES)

    @field_validator("task_id")
    @classmethod
    def _check_task_id(cls, value: str) -> str:
        if not HEX_ID_PATTERN.fullmatch(value):
            raise ValueError("Task IDs must be 32 hex characters.")
        return value


class PlanEditRequest(BaseModel):
    """The full list of scheduled tasks. Tasks left out are removed from the plan."""

    model_config = ConfigDict(extra="forbid")

    items: list[PlanEntry] = Field(max_length=MAX_PLAN_ITEMS)

    @field_validator("items")
    @classmethod
    def _check_unique(cls, value: list[PlanEntry]) -> list[PlanEntry]:
        ids = [entry.task_id for entry in value]
        if len(set(ids)) != len(ids):
            raise ValueError("Each task can appear once in a plan.")
        return value


def parse_plan_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError("Use the YYYY-MM-DD date format.") from None


def _profile(repo: Repository, user_id: str) -> dict[str, Any]:
    return repo.get_item(user_id, "PROFILE") or {}


@router.post("/{plan_date}/generate", status_code=201)
def generate(
    plan_date: str,
    user: Annotated[CurrentUser, Depends(sarvam_user)],
    repo: Annotated[Repository, Depends(get_repository)],
    sarvam: Annotated[SarvamClient | None, Depends(get_optional_sarvam)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    body: GenerateRequest | None = None,
) -> dict[str, Any]:
    """Build the plan for a date. Uses the request's minutes, else the user's daily minutes."""
    day = parse_plan_date(plan_date)
    profile = _profile(repo, user.user_id)
    available = (
        body.available_minutes
        if body is not None and body.available_minutes is not None
        else int(profile.get("daily_minutes") or DEFAULT_DAILY_MINUTES)
    )
    now = datetime.now(timezone.utc)
    return generate_plan(
        repo=repo,
        client=sarvam,
        user_id=user.user_id,
        plan_date=day,
        available_minutes=available,
        prism_enabled=settings.prism_enabled,
        model=settings.sarvam_chat_model,
        language=language_name(profile.get("lang_ui")),
        today=now.date(),
        now=now.isoformat(),
    )


@router.get("/{plan_date}")
def read_plan(
    plan_date: str,
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    return get_plan(repo, user.user_id, parse_plan_date(plan_date))


@router.put("/{plan_date}")
def replace_items(
    plan_date: str,
    body: PlanEditRequest,
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return edit_plan(
        repo=repo,
        user_id=user.user_id,
        plan_date=parse_plan_date(plan_date),
        entries=[(entry.task_id, entry.minutes) for entry in body.items],
        today=now.date(),
        now=now.isoformat(),
    )


@router.post("/{plan_date}/approve")
def approve(
    plan_date: str,
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    return approve_plan(
        repo=repo,
        user_id=user.user_id,
        plan_date=parse_plan_date(plan_date),
        now=datetime.now(timezone.utc).isoformat(),
    )
