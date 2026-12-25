from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.agents.planner import plan_sk
from app.agents.voice import summary_text, voice_language
from app.api.deps import CurrentUser, get_repository, get_sarvam, sarvam_user
from app.errors import PayloadTooLarge, UnsupportedMediaType, ValidationError
from app.sarvam.client import SarvamClient
from app.storage.base import Repository

router = APIRouter(prefix="/voice", tags=["voice"])

MAX_AUDIO_BYTES = 5 * 1024 * 1024  # design section 10
# Content types the browser recorder produces, mapped to the file extension sent to Saaras.
AUDIO_TYPES = {
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/ogg": "ogg",
}


def _media_type(request: Request) -> str:
    """The Content-Type without parameters, such as ;codecs=opus, in lower case."""
    return (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()


async def _read_audio(request: Request) -> bytes:
    """Read the raw body and stop as soon as it passes the size limit. The check uses the
    declared length first, then the bytes actually received."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_AUDIO_BYTES:
        raise PayloadTooLarge()
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_AUDIO_BYTES:
            raise PayloadTooLarge()
        chunks.append(chunk)
    if total == 0:
        raise ValidationError("No audio was received.")
    return b"".join(chunks)


@router.post("/transcribe")
async def transcribe(
    request: Request,
    user: Annotated[CurrentUser, Depends(sarvam_user)],
    sarvam: Annotated[SarvamClient, Depends(get_sarvam)],
) -> dict[str, str | None]:
    """Transcribe a recording. The body is the raw audio, and Content-Type gives its format.
    The audio stays in memory for this request only. Nothing is written to disk, so there
    is no upload file to delete (R12.4)."""
    media_type = _media_type(request)
    extension = AUDIO_TYPES.get(media_type)
    if extension is None:
        raise UnsupportedMediaType("Use a WebM, WAV, MP3 or OGG recording.")
    audio = await _read_audio(request)
    text, language = await run_in_threadpool(
        sarvam.transcribe,
        audio,
        filename=f"recording.{extension}",
        content_type=media_type,
    )
    return {"text": text, "language_code": language}


@router.post("/summary")
def summary(
    user: Annotated[CurrentUser, Depends(sarvam_user)],
    repo: Annotated[Repository, Depends(get_repository)],
    sarvam: Annotated[SarvamClient, Depends(get_sarvam)],
) -> Response:
    """Speak today's plan in the language from the user's profile. No other language is ever
    generated (R9.3). The response is WAV audio."""
    profile = repo.get_item(user.user_id, "PROFILE") or {}
    spec = voice_language(profile.get("lang_voice"))
    today = datetime.now(timezone.utc).date()
    plan = repo.get_item(user.user_id, plan_sk(today))
    audio = sarvam.speak(
        summary_text(plan, spec),
        language_code=spec.code,
        speaker=spec.speaker,
    )
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
