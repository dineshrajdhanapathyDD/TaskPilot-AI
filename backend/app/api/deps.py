import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Header, Request

from app.config import Settings
from app.errors import BadRequest, NotFound, RateLimited, SarvamError, Unauthorized
from app.ratelimit import execution_user_limit, sarvam_user_limit
from app.sarvam.client import SarvamClient
from app.security import decode_access_token
from app.storage.base import Repository


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    email: str


DEMO_SESSION_DAYS = 7
DEMO_SESSION_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-"
    r"[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$"
)


def get_repository(request: Request) -> Repository:
    return request.app.state.repository


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def demo_session(
    repo: Annotated[Repository, Depends(get_repository)],
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> CurrentUser:
    """Create a client-visible partition scoped only to a strict, random UUID v4."""
    if x_demo_session is None or not DEMO_SESSION_PATTERN.fullmatch(x_demo_session):
        raise BadRequest("A valid X-Demo-Session UUID v4 header is required.")
    try:
        session_uuid = UUID(x_demo_session)
    except (ValueError, AttributeError):
        raise BadRequest("A valid X-Demo-Session UUID v4 header is required.") from None
    if session_uuid.version != 4:
        raise BadRequest("A valid X-Demo-Session UUID v4 header is required.")

    user_id = f"demo-{str(session_uuid).lower()}"
    now = datetime.now(timezone.utc)
    repo.put_item(
        user_id,
        "DEMO_SESSION",
        {
            "created_at": now.isoformat(),
            "expires_at": int((now + timedelta(days=DEMO_SESSION_DAYS)).timestamp()),
        },
    )
    return CurrentUser(user_id=user_id, email="")


def current_user(
    repo: Annotated[Repository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise Unauthorized()
    user_id = decode_access_token(token.strip(), settings.jwt_secret.get_secret_value())
    user = repo.get_user_by_id(user_id)
    if user is None:
        raise Unauthorized()
    return CurrentUser(user_id=user.user_id, email=user.email)


def get_sarvam(request: Request) -> SarvamClient:
    client = request.app.state.sarvam
    if client is None:
        raise SarvamError("The AI service is not configured.")
    return client


def get_optional_sarvam(request: Request) -> SarvamClient | None:
    """The Sarvam client when one is configured. Routes that work without it, such as the
    planner, use the rules instead."""
    return request.app.state.sarvam


def sarvam_user(user: Annotated[CurrentUser, Depends(demo_session)]) -> CurrentUser:
    """Anonymous demo session, counted against the per-session Sarvam limit."""
    if not sarvam_user_limit.allow(user.user_id):
        raise RateLimited()
    return user


def execution_user(user: Annotated[CurrentUser, Depends(demo_session)]) -> CurrentUser:
    """Anonymous demo session, counted against the per-session execution limit."""
    if not execution_user_limit.allow(user.user_id):
        raise RateLimited()
    return user


def owned_item(repo: Repository, user: CurrentUser, sk: str) -> dict[str, Any]:
    """Return one of the user's records. Records of other users are never reachable here
    because every lookup is scoped to the signed-in user's partition. Missing and
    foreign records both return 404."""
    item = repo.get_item(user.user_id, sk)
    if item is None:
        raise NotFound()
    return item
