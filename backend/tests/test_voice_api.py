import base64
import json
import logging
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from typing import Any

import pytest

from app.agents.planner import plan_sk
from app.agents.voice import MAX_SPEECH_CHARS, VOICE_LANGUAGES, summary_text, voice_language
from app.security import decode_access_token
from app.storage.base import Repository
from support import JWT_TEST_SECRET, sign_up, scripted_http_sarvam

WAV = b"RIFF" + b"\x00" * 64
AUDIO_B64 = base64.b64encode(WAV).decode()
WEBM = b"\x1a\x45\xdf\xa3" + b"\x01" * 200
STT_BODY = {"request_id": "r-stt", "transcript": "add a task to call mom", "language_code": "en-IN"}
TTS_BODY = {"request_id": "r-tts", "audios": [AUDIO_B64]}
SIZE_LIMIT = 5 * 1024 * 1024
SPEECH_PATH = "/speech-to-text"
TTS_PATH = "/text-to-speech"


def _user_id(headers: dict[str, str]) -> str:
    token = headers["Authorization"].split()[1]
    return decode_access_token(token, JWT_TEST_SECRET)


def _audio_headers(headers: dict[str, str], content_type: str = "audio/webm") -> dict[str, str]:
    return {**headers, "Content-Type": content_type}


def _stream(total: int) -> Iterator[bytes]:
    for _ in range(total // 65536):
        yield b"\x00" * 65536
    if total % 65536:
        yield b"\x00" * (total % 65536)


# Transcription (R2.3, R12.4)


def test_transcribe_returns_text_from_saaras(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, STT_BODY))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "voice1@example.com")
    response = client.post(
        "/voice/transcribe",
        content=WEBM,
        headers=_audio_headers(headers, "audio/webm;codecs=opus"),
    )
    assert response.status_code == 200
    assert response.json() == {"text": "add a task to call mom", "language_code": "en-IN"}
    assert seen[0].url.path == SPEECH_PATH
    assert b"saaras:v4" in seen[0].content


def test_transcribe_requires_sign_in(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, STT_BODY))
    client, _ = build_client(sarvam)
    response = client.post(
        "/voice/transcribe",
        content=WEBM,
        headers={"Content-Type": "audio/webm"},
    )
    assert response.status_code == 401
    assert seen == []


def test_transcribe_rejects_unsupported_type_before_calling_sarvam(
    build_client: Callable[..., Any],
) -> None:
    sarvam, seen = scripted_http_sarvam((200, STT_BODY))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "voice2@example.com")
    response = client.post(
        "/voice/transcribe",
        content=WEBM,
        headers=_audio_headers(headers, "video/mp4"),
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"
    assert seen == []


def test_transcribe_rejects_declared_size_over_limit(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, STT_BODY))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "voice3@example.com")
    response = client.post(
        "/voice/transcribe",
        content=b"\x00" * (SIZE_LIMIT + 1),
        headers=_audio_headers(headers, "audio/wav"),
    )
    assert response.status_code == 413
    assert seen == []


def test_transcribe_rejects_streamed_body_over_limit(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, STT_BODY))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "voice4@example.com")
    response = client.post(
        "/voice/transcribe",
        content=_stream(SIZE_LIMIT + 1),
        headers=_audio_headers(headers, "audio/wav"),
    )
    assert response.status_code == 413
    assert seen == []


def test_transcribe_rejects_empty_body(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, STT_BODY))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "voice5@example.com")
    response = client.post(
        "/voice/transcribe",
        content=b"",
        headers=_audio_headers(headers, "audio/wav"),
    )
    assert response.status_code == 422
    assert seen == []


def test_transcribe_retries_rate_limit_then_succeeds(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((429, {}), (200, STT_BODY))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "voice6@example.com")
    response = client.post("/voice/transcribe", content=WEBM, headers=_audio_headers(headers))
    assert response.status_code == 200
    assert len(seen) == 2


def test_transcribe_maps_sarvam_failure_to_502_and_logs_no_audio(
    build_client: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    sarvam, _ = scripted_http_sarvam((400, {"error": {"message": "bad audio"}}))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "voice7@example.com")
    response = client.post("/voice/transcribe", content=WEBM, headers=_audio_headers(headers))
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_error"
    assert "sarvam_call_failed" in caplog.text
    assert base64.b64encode(WEBM).decode() not in caplog.text
    assert WEBM.hex() not in caplog.text


# Spoken summary (R9)


def _set_profile(repo: Repository, user_id: str, **attrs: Any) -> None:
    profile = repo.get_item(user_id, "PROFILE") or {}
    repo.put_item(user_id, "PROFILE", {**profile, **attrs})


def test_summary_speaks_plan_in_profile_language_only(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, TTS_BODY))
    client, repo = build_client(sarvam)
    headers = sign_up(client, "summary1@example.com")
    user_id = _user_id(headers)
    _set_profile(repo, user_id, lang_voice="hi")
    today = datetime.now(timezone.utc).date()
    repo.put_item(
        user_id,
        plan_sk(today),
        {"items": [{"title": "Submit the form", "minutes": 30}], "status": "Planned"},
    )
    response = client.post("/voice/summary", headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content == WAV
    assert len(seen) == 1
    assert seen[0].url.path == TTS_PATH
    body = json.loads(seen[0].content)
    assert body["language_code"] == "hi-IN"
    assert body["speaker"] == VOICE_LANGUAGES["hi"].speaker
    assert "Submit the form" in body["text"]
    assert "30" in body["text"]


def test_summary_defaults_to_english_without_profile(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, TTS_BODY))
    client, _ = build_client(sarvam)
    headers = sign_up(client, "summary2@example.com")
    response = client.post("/voice/summary", headers=headers)
    assert response.status_code == 200
    body = json.loads(seen[0].content)
    assert body["language_code"] == "en-IN"
    assert body["text"] == "You have no plan for today."


def test_summary_requires_sign_in(build_client: Callable[..., Any]) -> None:
    sarvam, seen = scripted_http_sarvam((200, TTS_BODY))
    client, _ = build_client(sarvam)
    assert client.post("/voice/summary").status_code == 401
    assert seen == []


def test_summary_without_sarvam_configured_returns_502(build_client: Callable[..., Any]) -> None:
    client, _ = build_client(None)
    headers = sign_up(client, "summary3@example.com")
    assert client.post("/voice/summary", headers=headers).status_code == 502


# Summary text rules


def test_voice_language_falls_back_to_english() -> None:
    assert voice_language(None).code == "en-IN"
    assert voice_language("fr").code == "en-IN"
    assert voice_language("ta").code == "ta-IN"


def test_summary_text_with_no_items_uses_the_empty_line() -> None:
    assert summary_text({"items": []}, VOICE_LANGUAGES["en"]) == "You have no plan for today."
    assert summary_text(None, VOICE_LANGUAGES["ta"]) == VOICE_LANGUAGES["ta"].empty


def test_summary_text_uses_singular_noun_for_one_task() -> None:
    text = summary_text({"items": [{"title": "Call mom", "minutes": 15}]}, VOICE_LANGUAGES["en"])
    assert text.startswith("Today you have 1 planned task, about 15 minutes.")
    assert "Call mom, 15 minutes." in text


def test_summary_text_stays_within_the_speech_limit() -> None:
    items = [{"title": "Task " + "x" * 180, "minutes": 5} for _ in range(40)]
    text = summary_text({"items": items}, VOICE_LANGUAGES["en"])
    assert len(text) <= MAX_SPEECH_CHARS
    kept = text.count("minutes.") - 1  # the header also ends with "minutes."
    assert text.startswith(f"Today you have {kept} planned tasks, about {kept * 5} minutes.")
