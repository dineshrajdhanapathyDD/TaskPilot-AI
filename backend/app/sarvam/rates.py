"""Sarvam list prices in INR, used to estimate what each call costs.

Source: https://docs.sarvam.ai/api/getting-started/pricing (Pay as you go column), read 2026-12-26.
Prices exclude GST. Chat models are on introductory pricing, as listed on that page.
Re-check the page before relying on these numbers. They change.

Credit conversion is separate: the docs say credits are worth rupees but do not state the
exchange rate for the balance. `DEFAULT_INR_PER_CREDIT` is an assumption until it is confirmed.
"""

from collections.abc import Mapping
from dataclasses import dataclass

# Assumption, not verified. Change it with the reporting script's --inr-per-credit option.
DEFAULT_INR_PER_CREDIT = 1.0


@dataclass(frozen=True)
class ChatRate:
    input_per_million: float
    cached_input_per_million: float
    output_per_million: float


CHAT_RATES: dict[str, ChatRate] = {
    "sarvam-105b": ChatRate(input_per_million=10.0, cached_input_per_million=0.25, output_per_million=25.0),
    "sarvam-105b-conversations": ChatRate(input_per_million=10.0, cached_input_per_million=0.25, output_per_million=25.0),
}
PRISM_INPUT_PER_MILLION = 4.0  # Prism bills input tokens only; output is 0
SAARAS_PER_MINUTE = 0.49  # speech to text, per minute of audio
BULBUL_V4_FLASH_PER_1000_CHARS = 2.00  # text to speech

# Saaras bills by audio duration, and the API does not report duration. The reply
# estimates it from upload size using these assumed byte rates.
WAV_BYTES_PER_SECOND = 32_000  # 16 kHz, mono, 16-bit PCM
COMPRESSED_BYTES_PER_SECOND = 4_000  # about 32 kbps (webm, ogg, mp3 speech)


def audio_seconds_estimate(size_bytes: int, content_type: str) -> float:
    """Estimate audio duration from the upload size. This is an estimate, not a measurement."""
    rate = WAV_BYTES_PER_SECOND if "wav" in content_type.lower() else COMPRESSED_BYTES_PER_SECOND
    return size_bytes / rate


def estimate_inr(model: str, measured: Mapping[str, float]) -> float:
    """Estimated cost in INR for one successful call. Unknown models cost 0 here and are
    flagged in the usage report, so a missing rate cannot hide spend silently."""
    if model in CHAT_RATES:
        rate = CHAT_RATES[model]
        cached = measured.get("cached_tokens", 0.0)
        uncached_input = max(measured.get("input_tokens", 0.0) - cached, 0.0)
        return (
            uncached_input * rate.input_per_million
            + cached * rate.cached_input_per_million
            + measured.get("output_tokens", 0.0) * rate.output_per_million
        ) / 1_000_000
    if model == "sarvam-prism":
        return measured.get("input_tokens", 0.0) * PRISM_INPUT_PER_MILLION / 1_000_000
    if model.startswith("saaras"):
        return measured.get("audio_seconds", 0.0) / 60 * SAARAS_PER_MINUTE
    if model.startswith("bulbul"):
        return measured.get("characters", 0.0) / 1000 * BULBUL_V4_FLASH_PER_1000_CHARS
    return 0.0


def is_priced(model: str) -> bool:
    return model in CHAT_RATES or model in {"sarvam-prism"} or model.startswith(("saaras", "bulbul"))
