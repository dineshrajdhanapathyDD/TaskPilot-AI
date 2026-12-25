import json
from typing import Any

import httpx
import pytest
from sarvamai import SarvamAI

from app.errors import SarvamError
from app.sarvam.client import SarvamClient
from support import SARVAM_TEST_KEY

TASK = "a" * 32
STATE = [{"task_id": TASK, "title": "Submit form", "days_left": 1, "estimated_minutes": 30}]
QUESTIONS: dict[str, Any] = {
    TASK: {
        "type": "choice",
        "instructions": {"task_id": TASK, "question": "Which priority?"},
        "criteria": {"urgent": "Due soon.", "low": "Not time-critical."},
    }
}


def prism_body(choice: str = "urgent", answer_type: str = "choice") -> dict[str, Any]:
    return {
        "model": "sarvam-prism",
        "answers": {
            TASK: {
                "type": answer_type,
                "choice": choice,
                "confidence": 0.9,
                "probabilities": {"urgent": 0.95, "low": 0.05},
            }
        },
        "usage": {"input_tokens": 10, "output_tokens": 0},
    }


def build(responses: list[httpx.Response]) -> tuple[SarvamClient, list[httpx.Request], list[float]]:
    seen: list[httpx.Request] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return responses[min(len(seen), len(responses)) - 1]

    http = httpx.Client(transport=httpx.MockTransport(handler))
    sdk = SarvamAI(api_subscription_key=SARVAM_TEST_KEY, httpx_client=http)
    return SarvamClient(SARVAM_TEST_KEY, sdk=sdk, sleep=sleeps.append), seen, sleeps


def test_decide_posts_prism_request_and_returns_choice() -> None:
    client, seen, _ = build([httpx.Response(200, json=prism_body())])
    answers = client.decide(STATE, QUESTIONS)
    assert answers == {TASK: ("urgent", {"urgent": 0.95, "low": 0.05})}
    assert seen[0].url.path.endswith("/v2/systemone")
    sent = json.loads(seen[0].content)
    assert sent["model"] == "sarvam-prism"
    assert set(sent["questions"]) == {TASK}


def test_decide_retries_503_once_then_succeeds() -> None:
    client, seen, sleeps = build([httpx.Response(503, json={"message": "busy"}), httpx.Response(200, json=prism_body())])
    assert client.decide(STATE, QUESTIONS)[TASK][0] == "urgent"
    assert len(seen) == 2
    assert sleeps == [1.0]


def test_decide_does_not_retry_422() -> None:
    client, seen, sleeps = build([httpx.Response(422, json={"message": "bad question"})])
    with pytest.raises(SarvamError):
        client.decide(STATE, QUESTIONS)
    assert len(seen) == 1
    assert sleeps == []


def test_decide_does_not_retry_500() -> None:
    client, seen, _ = build([httpx.Response(500, json={"message": "oops"})])
    with pytest.raises(SarvamError):
        client.decide(STATE, QUESTIONS)
    assert len(seen) == 1


def test_decide_rejects_a_non_choice_answer() -> None:
    client, _, _ = build([httpx.Response(200, json=prism_body(answer_type="noul"))])
    with pytest.raises(SarvamError):
        client.decide(STATE, QUESTIONS)
