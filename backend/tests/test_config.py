import pytest
from pydantic import ValidationError

from app.config import Settings

LONG_SECRET = "s" * 40


def test_production_requires_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", jwt_secret="")


def test_development_rejects_short_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="development", jwt_secret="short")


def test_development_accepts_long_jwt_secret() -> None:
    settings = Settings(_env_file=None, app_env="development", jwt_secret=LONG_SECRET)
    assert settings.jwt_access_minutes == 15


def test_dynamodb_backend_requires_table_name() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="test", storage_backend="dynamodb")


def test_test_env_allows_empty_jwt_secret() -> None:
    settings = Settings(_env_file=None, app_env="test")
    assert settings.jwt_secret.get_secret_value() == ""


def test_sarvam_key_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SARVAM_API_KEY", "env-key-value-123")
    settings = Settings(_env_file=None, app_env="test")
    assert settings.sarvam_api_key.get_secret_value() == "env-key-value-123"


def test_secrets_are_masked_in_repr() -> None:
    settings = Settings(_env_file=None, app_env="development", jwt_secret=LONG_SECRET)
    assert LONG_SECRET not in repr(settings)
    assert LONG_SECRET not in str(settings.model_dump())
