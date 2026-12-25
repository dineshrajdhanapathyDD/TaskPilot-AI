import base64
import json

import pytest

from app.errors import SarvamError
from support import SARVAM_TEST_KEY, scripted_http_sarvam

AUDIO = b"RIFF" + b"\x00" * 64
AUDIO_B64 = base64.b64encode(AUDIO).decode()
STT_BODY = {"request_id": "r-stt", "transcript": "hello there", "language_code": "en-IN"}
TTS_BODY = {"request_id": "r-tts", "audios": [AUDIO_B64]}


def test_transcribe_uses_saaras_v4_and_returns_transcript_and_language() -> None:
    client, seen = scripted_http_sarvam((200, STT_BODY))
    assert client.transcribe(b"audio", filename="a.webm", content_type="audio/webm") == (
        "hello there",
        "en-IN",
    )
    assert seen[0].url.path == "/speech-to-text"
    assert seen[0].headers["api-subscription-key"] == SARVAM_TEST_KEY
    assert b"saaras:v4" in seen[0].content
    assert b'name="mode"\r\n\r\ntranscribe' in seen[0].content


def test_transcribe_retries_503_with_backoff() -> None:
    client, seen = scripted_http_sarvam((503, {}), (200, STT_BODY))
    assert client.transcribe(b"audio", filename="a.wav", content_type="audio/wav")[0] == (
        "hello there"
    )
    assert len(seen) == 2


def test_transcribe_does_not_retry_bad_request() -> None:
    client, seen = scripted_http_sarvam((400, {"error": {"message": "bad audio"}}))
    with pytest.raises(SarvamError):
        client.transcribe(b"audio", filename="a.wav", content_type="audio/wav")
    assert len(seen) == 1


def test_transcribe_returns_no_language_when_service_omits_it() -> None:
    client, _ = scripted_http_sarvam((200, {"request_id": "r", "transcript": "hi"}))
    assert client.transcribe(b"audio", filename="a.wav", content_type="audio/wav") == ("hi", None)


def test_speak_uses_bulbul_v4_flash_and_returns_decoded_wav() -> None:
    client, seen = scripted_http_sarvam((200, TTS_BODY))
    assert client.speak("Hello.", language_code="en-IN", speaker="simran_en_customer") == AUDIO
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/text-to-speech"
    assert body["model"] == "bulbul:v4-flash"
    assert body["output_audio_codec"] == "wav"
    assert body["language_code"] == "en-IN"
    assert body["speaker"] == "simran_en_customer"


def test_speak_rejects_audio_that_is_not_base64() -> None:
    client, _ = scripted_http_sarvam((200, {"request_id": "r", "audios": ["!!not base64!!"]}))
    with pytest.raises(SarvamError):
        client.speak("Hello.", language_code="en-IN", speaker="simran_en_customer")


def test_speak_rejects_missing_audio() -> None:
    client, _ = scripted_http_sarvam((200, {"request_id": "r", "audios": []}))
    with pytest.raises(SarvamError):
        client.speak("Hello.", language_code="en-IN", speaker="simran_en_customer")
