"""Helpers shared by the test modules. conftest.py holds the pytest fixtures."""

import json
from pathlib import Path
from typing import Any

import httpx
from uuid import uuid4
from fastapi.testclient import TestClient
from sarvamai import SarvamAI

from app.sarvam.client import SarvamClient

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "sarvam"
SARVAM_TEST_KEY = "test-key-REDACTME-fixtures"
JWT_TEST_SECRET = "test-only-jwt-secret-" + "x" * 20
PASSWORD = "correct-horse-1"
_DEMO_IDS_BY_EMAIL: dict[str, str] = {}


def chat_envelope(content: Any) -> dict[str, Any]:
    """Wrap a model reply in the chat completions response shape. A string is sent as is,
    anything else is sent as JSON text, the way the model returns it."""
    text = content if isinstance(content, str) else json.dumps(content)
    return {
        "id": "fixture-response",
        "object": "chat.completion",
        "created": 1767225600,
        "model": "sarvam-105b",
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    }


def load_reply(name: str) -> dict[str, Any]:
    """Load a chat response fixture from tests/fixtures/sarvam/<name>."""
    payload = json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))
    return chat_envelope(payload["content"])


def sign_up(client: TestClient, email: str) -> dict[str, str]:
    """Return an isolated anonymous demo-session header for a test."""
    session = str(uuid4())
    _DEMO_IDS_BY_EMAIL[email] = f"demo-{session.lower()}"
    return {"X-Demo-Session": session}


def demo_user_id(headers: dict[str, str]) -> str:
    return f"demo-{headers['X-Demo-Session'].lower()}"


def demo_user_id_for_email(email: str) -> str:
    return _DEMO_IDS_BY_EMAIL[email]


def proposal_reply(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    """A chat response in which the model proposes one tool and its arguments."""
    return chat_envelope({"tool": tool, "args": args})

class FakeClient:
    """Stands in for SarvamClient in tests. Replies are dicts (sent as JSON text) or
    exceptions (raised). Each call takes the next scripted item."""

    def __init__(
        self,
        *,
        decision: dict[str, tuple[str, dict[str, float]]] | None = None,
        decide_error: bool = False,
        chat_replies: list[Any] | None = None,
    ) -> None:
        self.decision = decision or {}
        self.decide_error = decide_error
        self.chat_replies = list(chat_replies or [])
        self.decide_calls = 0
        self.chat_calls = 0

    def decide(self, state: Any, questions: dict[str, Any]) -> dict[str, Any]:
        from app.errors import SarvamError

        self.decide_calls += 1
        if self.decide_error:
            raise SarvamError()
        return self.decision

    def chat(self, messages: Any, *, model: str, max_tokens: int | None = None) -> str:
        self.chat_calls += 1
        item = self.chat_replies.pop(0)
        if isinstance(item, BaseException):
            raise item
        return json.dumps(item)


def scripted_http_sarvam(
    *responses: tuple[int, dict[str, Any]],
) -> tuple[SarvamClient, list[httpx.Request]]:
    """A real SarvamClient whose HTTP layer answers with (status, JSON body) pairs in order.
    The last pair repeats. Every request is recorded. Retry sleeps are skipped."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = responses[min(len(seen), len(responses)) - 1]
        return httpx.Response(status, json=body)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    sdk = SarvamAI(api_subscription_key=SARVAM_TEST_KEY, httpx_client=http)
    return SarvamClient(SARVAM_TEST_KEY, sdk=sdk, sleep=lambda _: None), seen


def batch_reply(*pairs: tuple[str, str]) -> dict[str, Any]:
    """A 105B priority batch reply: one (task ID, priority) pair per task."""
    return {"priorities": [{"task_id": task_id, "priority": level} for task_id, level in pairs]}
