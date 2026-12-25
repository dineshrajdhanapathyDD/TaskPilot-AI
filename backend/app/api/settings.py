"""User preferences: UI language, voice language, theme and daily minutes (design section 11,
R11.1, R11.2). The values are kept on the profile record. The email and password hash on that
record are never returned.
"""
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.agents.planner import DEFAULT_DAILY_MINUTES, MAX_DAILY_MINUTES
from app.api.deps import CurrentUser, current_user, get_repository
from app.storage.base import PROFILE_SK, Repository

router = APIRouter(prefix="/settings", tags=["settings"])

Language = Literal["en", "hi", "ta"]
Theme = Literal["light", "dark", "system"]

DEFAULTS: dict[str, Any] = {
    "lang_ui": "en",
    "lang_voice": "en",
    "theme": "system",
    "daily_minutes": DEFAULT_DAILY_MINUTES,
}


class SettingsUpdate(BaseModel):
    """Only the fields given are changed."""

    model_config = ConfigDict(extra="forbid")

    lang_ui: Language | None = None
    lang_voice: Language | None = None
    theme: Theme | None = None
    daily_minutes: int | None = Field(default=None, ge=1, le=MAX_DAILY_MINUTES)


def _view(profile: dict[str, Any]) -> dict[str, Any]:
    return {key: profile.get(key, default) for key, default in DEFAULTS.items()}


@router.get("")
def get_settings(
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    return _view(repo.get_item(user.user_id, PROFILE_SK) or {})


@router.put("")
def update_settings(
    body: SettingsUpdate,
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    profile = repo.get_item(user.user_id, PROFILE_SK) or {}
    changes = body.model_dump(exclude_none=True)
    if changes:
        # The whole profile is written back, so the email and password hash stay in place.
        profile = {**profile, **changes}
        repo.put_item(user.user_id, PROFILE_SK, profile)
    return _view(profile)
