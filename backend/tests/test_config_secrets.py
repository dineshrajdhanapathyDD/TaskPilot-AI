import pytest

from app.config import get_settings


def test_invalid_config_error_never_echoes_secret_values(monkeypatch):
    secret = "sk_test_SECRET_VALUE_DO_NOT_LEAK_123456"
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", secret)
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError) as info:
            get_settings()
    finally:
        get_settings.cache_clear()

    message = str(info.value)
    assert "JWT_SECRET" in message
    assert secret not in message
    assert secret[:12] not in message
    assert info.value.__cause__ is None
    assert info.value.__suppress_context__ is True
