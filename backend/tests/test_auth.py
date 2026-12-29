from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4

import jwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.api.deps import CurrentUser, demo_session
from app.config import Settings
from app.errors import Unauthorized
from app.main import create_app
from app.ratelimit import EmailRateLimit
from app.security import create_access_token, decode_access_token, hash_password, verify_password

JWT_SECRET = "test-only-jwt-secret-" + "x" * 20
PASSWORD = "correct-horse-1"


def _client() -> TestClient:
    settings = Settings(_env_file=None, app_env="test", jwt_secret=JWT_SECRET)
    app = create_app(settings)

    @app.get("/_t/me")
    def me(user: Annotated[CurrentUser, Depends(demo_session)]) -> dict[str, str]:
        return {"user_id": user.user_id}

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("path", ["/auth/register", "/auth/login"])
def test_auth_endpoints_return_gone(path: str) -> None:
    response = _client().post(path, json={"email": "ana@example.com", "password": PASSWORD})
    assert response.status_code == 410
    body = response.json()["error"]
    assert body["code"] == "gone"
    assert "demo version" in body["message"]


def test_missing_demo_session_header_returns_400() -> None:
    assert _client().get("/_t/me").status_code == 400


@pytest.mark.parametrize(
    "value",
    ["", "not-a-uuid", "12345678-1234-1234-1234-123456789abc", "550e8400-e29b-11d4-a716-446655440000"],
)
def test_malformed_or_non_v4_demo_session_returns_400(value: str) -> None:
    response = _client().get("/_t/me", headers={"X-Demo-Session": value})
    assert response.status_code == 400


def test_valid_uuid_v4_demo_session_maps_to_isolated_partition() -> None:
    session = str(uuid4())
    response = _client().get("/_t/me", headers={"X-Demo-Session": session})
    assert response.status_code == 200
    assert response.json()["user_id"] == f"demo-{session.lower()}"


def test_email_login_limit_allows_then_blocks_per_key() -> None:
    limit = EmailRateLimit("2/minute")
    assert limit.allow("ana@example.com")
    assert limit.allow("ana@example.com")
    assert not limit.allow("ana@example.com")


def test_password_hash_helpers_round_trip() -> None:
    password_hash = hash_password(PASSWORD)
    assert verify_password(PASSWORD, password_hash)
    assert not verify_password("another-password", password_hash)


def test_decode_accepts_valid_token() -> None:
    token = create_access_token("user-1", JWT_SECRET, minutes=5)
    assert decode_access_token(token, JWT_SECRET) == "user-1"


def test_decode_rejects_expired_token() -> None:
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    token = jwt.encode({"sub": "user-1", "exp": past}, JWT_SECRET, algorithm="HS256")
    with pytest.raises(Unauthorized):
        decode_access_token(token, JWT_SECRET)
