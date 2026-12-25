import re
from datetime import datetime, timezone
from functools import lru_cache
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.deps import get_app_settings, get_repository
from app.config import Settings
from app.errors import RateLimited, Unauthorized
from app.ratelimit import LOGIN_RATE, limiter, login_email_limit
from app.security import (
    BCRYPT_MAX_BYTES,
    create_access_token,
    hash_password,
    verify_password,
)
from app.storage.base import Repository, UserRecord

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_EMAIL_LENGTH = 254
MIN_PASSWORD_LENGTH = 8
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
INVALID_LOGIN_MESSAGE = "Invalid email or password."


def _normalize_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.fullmatch(email):
        raise ValueError("Enter a valid email address.")
    return email


def _check_password_size(value: str) -> str:
    # bcrypt ignores bytes past 72 and newer versions raise an error, so reject them here.
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError(f"Password must be at most {BCRYPT_MAX_BYTES} bytes.")
    return value


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=MIN_PASSWORD_LENGTH)

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return _check_password_size(value)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return _check_password_size(value)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    # Checked against when the email is unknown, so unknown and wrong-password logins take
    # about the same time.
    return hash_password("timing-equalizer")


def _token_response(user_id: str, settings: Settings) -> TokenResponse:
    token = create_access_token(
        user_id,
        settings.jwt_secret.get_secret_value(),
        settings.jwt_access_minutes,
    )
    return TokenResponse(access_token=token, expires_in=settings.jwt_access_minutes * 60)


@router.post("/register", status_code=201, response_model=TokenResponse)
def register(
    body: RegisterRequest,
    repo: Annotated[Repository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TokenResponse:
    user = UserRecord(
        user_id=uuid4().hex,
        email=body.email,
        password_hash=hash_password(body.password),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    repo.create_user(user)
    return _token_response(user.user_id, settings)


@router.post("/login", response_model=TokenResponse)
@limiter.limit(LOGIN_RATE)
def login(
    request: Request,
    body: LoginRequest,
    repo: Annotated[Repository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TokenResponse:
    if not login_email_limit.allow(body.email):
        raise RateLimited()
    user = repo.get_user_by_email(body.email)
    if user is None:
        verify_password(body.password, _dummy_hash())
        raise Unauthorized(INVALID_LOGIN_MESSAGE)
    if not verify_password(body.password, user.password_hash):
        raise Unauthorized(INVALID_LOGIN_MESSAGE)
    return _token_response(user.user_id, settings)
