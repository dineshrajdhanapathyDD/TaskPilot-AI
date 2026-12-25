from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.agents.planning import break_down_goal
from app.api.deps import (
    CurrentUser,
    get_app_settings,
    get_repository,
    get_sarvam,
    owned_item,
    sarvam_user,
)
from app.config import Settings
from app.sarvam.client import SarvamClient
from app.storage.base import Repository

router = APIRouter(prefix="/goals", tags=["goals"])


@router.post("/{goal_id}/breakdown")
def breakdown_goal(
    goal_id: str,
    user: Annotated[CurrentUser, Depends(sarvam_user)],
    repo: Annotated[Repository, Depends(get_repository)],
    sarvam: Annotated[SarvamClient, Depends(get_sarvam)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, Any]:
    """Break a goal into 3 to 10 subtasks. The result replaces any earlier breakdown."""
    # Ownership is checked before Sarvam is called, so other users' goals cost nothing.
    goal = owned_item(repo, user, f"GOAL#{goal_id}")
    subtasks = break_down_goal(
        sarvam,
        title=goal["title"],
        raw_input=goal.get("raw_input", ""),
        model=settings.sarvam_chat_model,
    )
    plan = [subtask.model_dump() for subtask in subtasks]
    goal["plan"] = plan
    goal["plan_generated_at"] = datetime.now(timezone.utc).isoformat()
    repo.put_item(user.user_id, f"GOAL#{goal_id}", goal)
    return {"goal_id": goal_id, "plan": plan}
