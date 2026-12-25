from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.api.deps import CurrentUser, current_user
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
    def me(user: Annotated[CurrentUser, Depends(current_user)]) -> dict[str, str]:
        return {"email": user.email}

    return TestClient(app, raise_server_exceptions=False)


def _register(client: TestClient, email: str = "ana@example.com") -> dict[str, object]:
    response = client.post("/auth/register", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return response.json()


def test_register_returns_token_and_normalizes_email() -> None:
    client = _client()
    body = _register(client, email="  Ana@Example.COM ")
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert isinstance(body["access_token"], str)
    login = client.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD})
    assert login.status_code == 200


def test_register_stores_bcrypt_hash_not_the_password() -> None:
    client = _client()
    response = client.post("/auth/register", json={"email": "ana@example.com", "password": PASSWORD})
    assert PASSWORD not in response.text
    repo = client.app.state.repository  # type: ignore[attr-defined]
    stored = repo.get_user_by_email("ana@example.com")
    assert stored is not None
    assert stored.password_hash.startswith("$2b$")
    assert PASSWORD not in stored.password_hash
    assert verify_password(PASSWORD, stored.password_hash)


def test_duplicate_email_returns_409() -> None:
    client = _client()
    _register(client)
    response = client.post("/auth/register", json={"email": "ANA@example.com", "password": PASSWORD})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": PASSWORD},
        {"email": "ana@example.com", "password": "short"},
        {"email": "ana@example.com", "password": "é" * 37},  # 74 bytes, over bcrypt's 72
        {"email": "ana@example.com", "password": PASSWORD, "is_admin": True},
    ],
)
def test_invalid_registration_is_rejected_without_echoing_input(payload: dict[str, object]) -> None:
    response = _client().post("/auth/register", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert PASSWORD not in response.text


def test_login_returns_token_for_correct_password() -> None:
    client = _client()
    _register(client)
    response = client.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"


def test_wrong_password_and_unknown_email_return_same_error() -> None:
    client = _client()
    _register(client)
    wrong = client.post("/auth/login", json={"email": "ana@example.com", "password": "wrong-pass-9"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "unauthorized"


def test_login_is_rate_limited_per_ip_with_error_shape() -> None:
    client = _client()
    _register(client)
    for _ in range(5):
        response = client.post(
            "/auth/login", json={"email": "ana@example.com", "password": "wrong-pass-9"}
        )
        assert response.status_code == 401
    limited = client.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD})
    assert limited.status_code == 429
    body = limited.json()["error"]
    assert body["code"] == "rate_limited"
    assert body["request_id"] == limited.headers["X-Request-ID"]


def test_email_login_limit_allows_then_blocks_per_key() -> None:
    limit = EmailRateLimit("2/minute")
    assert limit.allow("ana@example.com")
    assert limit.allow("ana@example.com")
    assert not limit.allow("ana@example.com")
    assert limit.allow("bo@example.com")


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


def test_decode_rejects_wrong_secret() -> None:
    token = create_access_token("user-1", JWT_SECRET, minutes=5)
    with pytest.raises(Unauthorized):
        decode_access_token(token, "another-secret-value-that-is-long-enough")


def test_decode_rejects_unsigned_token() -> None:
    future = datetime.now(timezone.utc) + timedelta(minutes=5)
    token = jwt.encode({"sub": "user-1", "exp": future}, None, algorithm="none")
    with pytest.raises(Unauthorized):
        decode_access_token(token, JWT_SECRET)


def test_protected_route_requires_valid_token() -> None:
    client = _client()
    _register(client)
    assert client.get("/_t/me").status_code == 401
    assert client.get("/_t/me", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/_t/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401

    token = client.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}
    ).json()["access_token"]
    ok = client.get("/_t/me", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200
    assert ok.json() == {"email": "ana@example.com"}


def test_token_for_deleted_user_is_rejected() -> None:
    client = _client()
    token = create_access_token("no-such-user", JWT_SECRET, minutes=5)
    response = client.get("/_t/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
