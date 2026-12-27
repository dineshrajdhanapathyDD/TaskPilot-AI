"""Output limit and empty-reply retry for Sarvam chat. The proposal call uses a larger limit, because
reasoning tokens count against the output cap. All calls go to fake SDK objects; nothing is sent."""

import json
import logging
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents import execution
from app.agents.execution import PROPOSAL_MAX_TOKENS
from app.errors import SarvamError
from app.sarvam.client import SarvamClient

KEY = "test-key-REDACTME-tokens"
MESSAGES = [{"role": "user", "content": "Propose one action."}]


def _reply(content: str, finish: str = "stop") -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish)],
        usage=None,
    )


class _Completions:
    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def completions(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.outcomes.pop(0)


class FakeSDK:
    def __init__(self, outcomes: list[Any]) -> None:
        self.chat = _Completions(outcomes)


def _client(outcomes: list[Any]) -> tuple[SarvamClient, FakeSDK]:
    sdk = FakeSDK(outcomes)
    return SarvamClient(KEY, sdk=sdk, sleep=lambda _: None), sdk


def test_max_tokens_is_sent_when_given() -> None:
    client, sdk = _client([_reply('{"ok": true}')])
    client.chat(MESSAGES, model="sarvam-105b", max_tokens=8192)
    assert sdk.chat.calls[0]["max_tokens"] == 8192


def test_max_tokens_is_not_sent_when_not_given() -> None:
    client, sdk = _client([_reply("hello")])
    client.chat(MESSAGES, model="sarvam-105b")
    assert "max_tokens" not in sdk.chat.calls[0]


def test_empty_reply_is_retried_once_and_the_second_reply_is_used() -> None:
    client, sdk = _client([_reply("", "length"), _reply("the answer")])
    assert client.chat(MESSAGES, model="sarvam-105b", max_tokens=8192) == "the answer"
    assert len(sdk.chat.calls) == 2


def test_two_empty_replies_raise_a_sarvam_error() -> None:
    client, sdk = _client([_reply("", "length"), _reply("", "length")])
    with pytest.raises(SarvamError):
        client.chat(MESSAGES, model="sarvam-105b", max_tokens=8192)
    assert len(sdk.chat.calls) == 2


def test_empty_reply_log_has_the_finish_reason_and_no_reply_text(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="app.sarvam")
    client, _ = _client([_reply("", "length"), _reply("secret-user-words-in-reply")])
    client.chat(MESSAGES, model="sarvam-105b")

    records = [r for r in caplog.records if r.getMessage() == "sarvam_empty_reply"]
    assert records, "the empty reply should be logged"
    assert records[0].__dict__["fields"]["finish_reason"] == "length"
    logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "secret-user-words-in-reply" not in logged


class _RecordingClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def chat(self, messages: Any, *, model: str, max_tokens: int | None = None) -> str:
        self.calls.append({"model": model, "max_tokens": max_tokens})
        return json.dumps({"tool": "organize_task_list", "args": {"task_ids": ["t1"], "order": "priority", "group_by": "priority"}})


def test_the_proposal_call_uses_the_proposal_limit() -> None:
    assert PROPOSAL_MAX_TOKENS == 8192
    recorder = _RecordingClient()
    task = {"task_id": "t1", "title": "Prepare the demo slides", "description": "", "deadline": None, "estimated_minutes": 45}
    execution.propose_action(recorder, model="sarvam-105b", task=task, open_tasks=[task])  # type: ignore[arg-type]
    assert recorder.calls[0]["max_tokens"] == PROPOSAL_MAX_TOKENS
