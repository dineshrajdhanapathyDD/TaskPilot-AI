"""Helpers shared by the test modules. conftest.py holds the pytest fixtures."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "sarvam"
SARVAM_TEST_KEY = "test-key-REDACTME-fixtures"
JWT_TEST_SECRET = "test-only-jwt-secret-" + "x" * 20
PASSWORD = "correct-horse-1"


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
    """Register an account and return the Authorization header for it."""
    token = client.post("/auth/register", json={"email": email, "password": PASSWORD}).json()[
        "access_token"
    ]
    return {"Authorization": f"Bearer {token}"}


def proposal_reply(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    """A chat response in which the model proposes one tool and its arguments."""
    return chat_envelope({"tool": tool, "args": args})
