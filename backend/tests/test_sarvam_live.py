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
