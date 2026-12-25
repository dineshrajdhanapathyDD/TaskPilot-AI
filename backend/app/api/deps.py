from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header, Request

from app.config import Settings
from app.errors import NotFound, Unauthorized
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


def owned_item(repo: Repository, user: CurrentUser, sk: str) -> dict[str, Any]:
    """Return one of the user's records. Records of other users are never reachable here
    because every lookup is scoped to the signed-in user's partition. Missing and
    foreign records both return 404."""
    item = repo.get_item(user.user_id, sk)
    if item is None:
        raise NotFound()
    return item
