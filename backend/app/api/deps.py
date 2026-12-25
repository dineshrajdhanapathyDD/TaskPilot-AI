from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header, Request

from app.config import Settings
from app.errors import NotFound, RateLimited, SarvamError, Unauthorized
from app.ratelimit import execution_user_limit, sarvam_user_limit
from app.sarvam.client import SarvamClient
from app.security import decode_access_token
from app.storage.base import Repository


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    email: str


def get_repository(request: Request) -> Repository:
    return request.app.state.repository


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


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


def sarvam_user(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    """Signed-in user, counted against the per-user Sarvam limit."""
    if not sarvam_user_limit.allow(user.user_id):
        raise RateLimited()
    return user


def execution_user(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    """Signed-in user, counted against the per-user execution limit."""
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
