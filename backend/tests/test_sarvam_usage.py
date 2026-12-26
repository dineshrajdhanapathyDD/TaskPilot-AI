import base64
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from sarvamai.core.api_error import ApiError

from app.sarvam.client import SarvamClient
from app.sarvam.rates import audio_seconds_estimate, estimate_inr
from app.sarvam.usage import DynamoUsageStore, MemoryUsageStore, current_period

KEY = "test-key-REDACTME-98765"
MESSAGES = [{"role": "user", "content": "Say hi."}]


class _Completions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = list(outcomes)

    def completions(self, **kwargs: object) -> object:
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class _TTS:
    def __init__(self, audio: bytes) -> None:
        self.audio = audio

    def convert(self, **kwargs: object) -> object:
        return SimpleNamespace(audios=[base64.b64encode(self.audio).decode()])


class FakeSDK:
    def __init__(self, outcomes: list[object] | None = None, audio: bytes = b"RIFF") -> None:
        self.chat = _Completions(outcomes or [])
        self.text_to_speech = _TTS(audio)


class FailingStore:
    def add(self, period: str, model: str, values: Any) -> None:
        raise RuntimeError("table is down")

    def read(self, period: str) -> dict[str, dict[str, float]]:
        return {}


def _chat_reply(prompt: int, completion: int, cached: int | None = None) -> SimpleNamespace:
    details = SimpleNamespace(cached_tokens=cached) if cached is not None else None
    usage = SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion, prompt_tokens_details=details)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Hello."))],
        usage=usage,
    )


def _api_error(status: int) -> ApiError:
    return ApiError(status_code=status, body={"detail": "nope"})


def _client(outcomes: list[object], usage: MemoryUsageStore) -> SarvamClient:
    return SarvamClient(KEY, sdk=FakeSDK(outcomes), sleep=lambda _: None, usage=usage)


def _period_counters(store: MemoryUsageStore, model: str) -> dict[str, float]:
    return store.read(current_period())[model]


# Rate math

def test_chat_cost_uses_listed_inr_rates_per_million_tokens():
    cost = estimate_inr("sarvam-105b", {"input_tokens": 1_000_000, "output_tokens": 1_000_000})
    assert cost == pytest.approx(10.0 + 25.0)


def test_cached_input_tokens_bill_at_cached_rate():
    cost = estimate_inr("sarvam-105b", {"input_tokens": 1_000_000, "cached_tokens": 1_000_000})
    assert cost == pytest.approx(0.25)


def test_prism_bills_input_only_at_4_inr_per_million():
    assert estimate_inr("sarvam-prism", {"input_tokens": 250_000, "output_tokens": 0}) == pytest.approx(1.0)


def test_saaras_bills_per_minute_and_bulbul_per_thousand_characters():
    assert estimate_inr("saaras:v4", {"audio_seconds": 120}) == pytest.approx(0.98)
    assert estimate_inr("bulbul:v4-flash", {"characters": 1500}) == pytest.approx(3.0)


def test_unknown_model_is_not_priced_silently_as_a_guess():
    assert estimate_inr("some-new-model", {"input_tokens": 10_000}) == 0.0


def test_audio_estimate_depends_on_codec():
    assert audio_seconds_estimate(32_000 * 10, "audio/wav") == pytest.approx(10.0)
    assert audio_seconds_estimate(4_000 * 10, "audio/webm") == pytest.approx(10.0)


# Stores

def test_memory_store_accumulates_per_model_and_period():
    store = MemoryUsageStore()
    store.add("2026-12", "sarvam-105b", {"requests": 1, "input_tokens": 100})
    store.add("2026-12", "sarvam-105b", {"requests": 1, "input_tokens": 50})
    store.add("2026-11", "sarvam-105b", {"requests": 7})

    assert store.read("2026-12") == {"sarvam-105b": {"requests": 2, "input_tokens": 150}}
    assert store.read("2026-11") == {"sarvam-105b": {"requests": 7}}


def test_period_is_the_utc_month():
    assert current_period(datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)) == "2026-12"


class FakeTable:
    def __init__(self, pages: list[dict[str, Any]] | None = None) -> None:
        self.updates: list[dict[str, Any]] = []
        self.queries: list[dict[str, Any]] = []
        self._pages = list(pages or [])

    def update_item(self, **kwargs: Any) -> None:
        self.updates.append(kwargs)

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.queries.append(kwargs)
        return self._pages.pop(0)


def test_dynamo_add_uses_atomic_add_with_decimal_values():
    table = FakeTable()
    DynamoUsageStore(table).add("2026-12", "sarvam-105b", {"requests": 1, "est_inr": 0.0123456789})

    update = table.updates[0]
    assert update["Key"] == {"PK": "USAGE#2026-12", "SK": "MODEL#sarvam-105b"}
    assert update["UpdateExpression"] == "ADD #n0 :v0, #n1 :v1"
    assert update["ExpressionAttributeNames"] == {"#n0": "requests", "#n1": "est_inr"}
    assert update["ExpressionAttributeValues"][":v0"] == Decimal("1.0")
    assert update["ExpressionAttributeValues"][":v1"] == Decimal("0.012346")


def test_dynamo_rejects_unknown_counter_names():
    with pytest.raises(ValueError):
        DynamoUsageStore(FakeTable()).add("2026-12", "sarvam-105b", {"not_a_counter": 1})


def test_dynamo_read_follows_pagination():
    table = FakeTable(
        pages=[
            {
                "Items": [{"SK": "MODEL#sarvam-105b", "requests": Decimal("3"), "est_inr": Decimal("0.5")}],
                "LastEvaluatedKey": {"PK": "USAGE#2026-12", "SK": "MODEL#sarvam-105b"},
            },
            {"Items": [{"SK": "MODEL#sarvam-prism", "requests": Decimal("1")}]},
        ]
    )
    result = DynamoUsageStore(table).read("2026-12")

    assert result == {
        "sarvam-105b": {"requests": 3.0, "est_inr": 0.5},
        "sarvam-prism": {"requests": 1.0},
    }
    assert len(table.queries) == 2


# Client recording

def test_successful_chat_records_request_tokens_and_estimated_cost():
    usage = MemoryUsageStore()
    client = _client([_chat_reply(prompt=1000, completion=200, cached=400)], usage)

    client.chat(MESSAGES, model="sarvam-105b")

    counters = _period_counters(usage, "sarvam-105b")
    assert counters["requests"] == 1
    assert counters["input_tokens"] == 1000
    assert counters["cached_tokens"] == 400
    assert counters["output_tokens"] == 200
    assert "errors" not in counters
    expected = estimate_inr("sarvam-105b", {"input_tokens": 1000, "cached_tokens": 400, "output_tokens": 200})
    assert counters["est_inr"] == pytest.approx(expected)


def test_rate_limit_then_success_counts_both_attempts_and_one_error():
    usage = MemoryUsageStore()
    client = _client([_api_error(429), _chat_reply(prompt=10, completion=5)], usage)

    client.chat(MESSAGES, model="sarvam-105b")

    counters = _period_counters(usage, "sarvam-105b")
    assert counters["requests"] == 2
    assert counters["errors"] == 1
    assert counters["rate_limited"] == 1
    assert counters["input_tokens"] == 10


def test_quota_error_402_is_counted_separately_and_costs_nothing():
    usage = MemoryUsageStore()
    client = _client([_api_error(402)], usage)

    with pytest.raises(Exception):
        client.chat(MESSAGES, model="sarvam-105b")

    counters = _period_counters(usage, "sarvam-105b")
    assert counters["requests"] == 1
    assert counters["errors"] == 1
    assert counters["quota_errors"] == 1
    assert counters.get("est_inr", 0.0) == 0.0


def test_speech_synthesis_records_characters_and_cost():
    usage = MemoryUsageStore()
    client = _client([], usage)

    client.speak("namaste " * 100, language_code="hi-IN", speaker="shreya")

    counters = _period_counters(usage, "bulbul:v4-flash")
    assert counters["characters"] == 800
    assert counters["est_inr"] == pytest.approx(800 / 1000 * 2.0)


def test_usage_store_failure_never_breaks_the_reply():
    client = SarvamClient(KEY, sdk=FakeSDK([_chat_reply(prompt=5, completion=2)]), sleep=lambda _: None, usage=FailingStore())

    assert client.chat(MESSAGES, model="sarvam-105b") == "Hello."


def test_client_without_usage_store_still_works():
    client = SarvamClient(KEY, sdk=FakeSDK([_chat_reply(prompt=5, completion=2)]), sleep=lambda _: None)

    assert client.chat(MESSAGES, model="sarvam-105b") == "Hello."
