import io
import logging
from types import SimpleNamespace

import pytest
from sarvamai.core.api_error import ApiError

from app.errors import SarvamError
from app.logging_setup import JsonFormatter
from app.sarvam.client import SarvamClient

KEY = "test-key-REDACTME-12345"
MESSAGES = [{"role": "user", "content": "Say hi."}]


class _Completions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    def completions(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeSDK:
    def __init__(self, outcomes: list[object]) -> None:
        self.chat = _Completions(outcomes)


def _reply(text: str) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def _api_error(status: int) -> ApiError:
    return ApiError(status_code=status, body={"detail": "upstream said no"})


def _client(outcomes: list[object]) -> tuple[SarvamClient, FakeSDK, list[float]]:
    sdk = FakeSDK(outcomes)
    sleeps: list[float] = []
    client = SarvamClient(KEY, sdk=sdk, sleep=sleeps.append)
    return client, sdk, sleeps


def test_returns_reply_text_and_turns_off_sdk_retries() -> None:
    client, sdk, sleeps = _client([_reply("Hello there.")])
    assert client.chat(MESSAGES, model="sarvam-105b") == "Hello there."
    call = sdk.chat.calls[0]
    assert call["model"] == "sarvam-105b"
    assert call["request_options"] == {"max_retries": 0}
    assert sleeps == []


def test_retries_429_once_then_succeeds() -> None:
    client, sdk, sleeps = _client([_api_error(429), _reply("ok")])
    assert client.chat(MESSAGES, model="sarvam-105b") == "ok"
    assert len(sdk.chat.calls) == 2
    assert sleeps == [1.0]


def test_retries_5xx_with_backoff_then_raises() -> None:
    client, sdk, sleeps = _client([_api_error(503), _api_error(500), _api_error(502)])
    with pytest.raises(SarvamError):
        client.chat(MESSAGES, model="sarvam-105b")
    assert len(sdk.chat.calls) == 3
    assert sleeps == [1.0, 2.0]


def test_does_not_retry_client_errors() -> None:
    client, sdk, sleeps = _client([_api_error(400)])
    with pytest.raises(SarvamError):
        client.chat(MESSAGES, model="sarvam-105b")
    assert len(sdk.chat.calls) == 1
    assert sleeps == []


def test_does_not_retry_transport_errors() -> None:
    client, sdk, sleeps = _client([TimeoutError("slow")])
    with pytest.raises(SarvamError):
        client.chat(MESSAGES, model="sarvam-105b")
    assert len(sdk.chat.calls) == 1
    assert sleeps == []


def test_empty_reply_raises() -> None:
    client, _, _ = _client([_reply("   ")])
    with pytest.raises(SarvamError):
        client.chat(MESSAGES, model="sarvam-105b")


def test_missing_key_is_rejected() -> None:
    with pytest.raises(SarvamError):
        SarvamClient("")


def test_logs_never_contain_the_key() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app.sarvam")
    logger.addHandler(handler)
    try:
        # The error body echoes the key, as a bad upstream response might.
        sdk = FakeSDK([ApiError(status_code=400, body={"key": KEY})])
        client = SarvamClient(KEY, sdk=sdk, sleep=lambda _: None)
        with pytest.raises(SarvamError):
            client.chat(MESSAGES, model="sarvam-105b")
    finally:
        logger.removeHandler(handler)
    output = stream.getvalue()
    assert "sarvam_call_failed" in output
    assert KEY not in output
