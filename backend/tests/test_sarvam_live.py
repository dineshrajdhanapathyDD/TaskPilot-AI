import pytest

from app.config import get_settings
from app.sarvam.client import SarvamClient

pytestmark = pytest.mark.live


def test_live_chat_call_returns_text() -> None:
    settings = get_settings()
    if not settings.sarvam_api_key.get_secret_value():
        pytest.skip("SARVAM_API_KEY is not set")
    client = SarvamClient.from_settings(settings)
    reply = client.chat(
        [{"role": "user", "content": "Say hello in one short sentence."}],
        model=settings.sarvam_chat_model,
    )
    assert reply.strip()


def test_live_prism_decision_returns_a_choice() -> None:
    settings = get_settings()
    if not settings.sarvam_api_key.get_secret_value():
        pytest.skip("SARVAM_API_KEY is not set")
    task_id = "a" * 32
    client = SarvamClient.from_settings(settings)
    answers = client.decide(
        [{"task_id": task_id, "title": "Submit the form", "days_left": 1, "estimated_minutes": 30}],
        {
            task_id: {
                "type": "choice",
                "instructions": {"task_id": task_id, "question": "Which priority fits this task?"},
                "criteria": {"urgent": "Due soon.", "low": "Not time-critical."},
            }
        },
    )
    choice, probabilities = answers[task_id]
    assert choice in {"urgent", "low"}
    assert abs(sum(probabilities.values()) - 1.0) < 0.01
