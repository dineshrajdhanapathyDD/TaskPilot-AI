from datetime import date, datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.agents.insights import dashboard, history
from app.api.deps import CurrentUser, current_user, get_repository
from app.storage.base import Repository

router = APIRouter(tags=["dashboard"])

MAX_STATUS_FILTER_LENGTH = 30


@router.get("/dashboard")
def get_dashboard(
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return dashboard(repo, user.user_id, today=now.date(), now=now)


@router.get("/history")
def get_history(
    user: Annotated[CurrentUser, Depends(current_user)],
    repo: Annotated[Repository, Depends(get_repository)],
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    status: Annotated[str | None, Query(max_length=MAX_STATUS_FILTER_LENGTH)] = None,
) -> dict[str, Any]:
    return history(repo, user.user_id, start=start, end=end, status=status)
