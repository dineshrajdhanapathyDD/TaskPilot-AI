import pytest

from app.agents.voice import VOICE_LANGUAGES
from app.config import get_settings
from app.sarvam.client import SarvamClient

pytestmark = pytest.mark.live


@pytest.mark.parametrize("lang", ["hi", "ta"])
def test_live_speaker_for_each_voice_language(lang: str) -> None:
    """One Bulbul call per language confirms that the chosen persona is accepted."""
    settings = get_settings()
    if not settings.sarvam_api_key.get_secret_value():
        pytest.skip("SARVAM_API_KEY is not set")
    spec = VOICE_LANGUAGES[lang]
    client = SarvamClient.from_settings(settings)
    text = "नमस्ते।" if lang == "hi" else "வணக்கம்."
    audio = client.speak(text, language_code=spec.code, speaker=spec.speaker)
    assert audio[:4] == b"RIFF"


def test_live_tts_then_stt_round_trip() -> None:
    """One Bulbul call makes the WAV, and one Saaras call transcribes it back."""
    settings = get_settings()
    if not settings.sarvam_api_key.get_secret_value():
        pytest.skip("SARVAM_API_KEY is not set")
    client = SarvamClient.from_settings(settings)
    audio = client.speak(
        "Hello, this is a test.",
        language_code="en-IN",
        speaker="simran_en_customer",
    )
    assert audio[:4] == b"RIFF"
    transcript, _ = client.transcribe(audio, filename="recording.wav", content_type="audio/wav")
    assert "hello" in transcript.lower()
