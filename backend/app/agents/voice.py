"""Voice output (R9). The spoken summary is built from the stored plan, without a model call.
Only the language in the user's profile is ever spoken (R9.3).
"""

from dataclasses import dataclass
from typing import Any

# Bulbul limit per REST request (design section Bulbul).
MAX_SPEECH_CHARS = 2500


@dataclass(frozen=True)
class VoiceLanguage:
    code: str
    speaker: str
    noun_one: str
    noun_many: str
    empty: str
    header: str  # {count}, {noun}, {minutes}
    item: str  # {title}, {minutes}


VOICE_LANGUAGES: dict[str, VoiceLanguage] = {
    # Persona IDs come from the bulbul:v4-flash catalog. Checked live in phase 6.
    "en": VoiceLanguage(
        code="en-IN",
        speaker="simran_en_customer",
        noun_one="task",
        noun_many="tasks",
        empty="You have no plan for today.",
        header="Today you have {count} planned {noun}, about {minutes} minutes.",
        item="{title}, {minutes} minutes.",
    ),
    "hi": VoiceLanguage(
        code="hi-IN",
        speaker="shubh_hi_customer",
        noun_one="कार्य",
        noun_many="कार्य",
        empty="आज के लिए कोई योजना नहीं है।",
        header="आज की योजना में {count} {noun} हैं, लगभग {minutes} मिनट।",
        item="{title}, {minutes} मिनट।",
    ),
    "ta": VoiceLanguage(
        code="ta-IN",
        speaker="nila_ta_customer",
        noun_one="பணி",
        noun_many="பணிகள்",
        empty="இன்றைக்கு திட்டம் எதுவும் இல்லை.",
        header="இன்று {count} {noun} திட்டமிடப்பட்டுள்ளன, சுமார் {minutes} நிமிடங்கள்.",
        item="{title}, {minutes} நிமிடங்கள்.",
    ),
}
DEFAULT_VOICE_LANGUAGE = "en"


def voice_language(lang_voice: object) -> VoiceLanguage:
    """The profile's voice language. Anything unknown or unset falls back to English."""
    return VOICE_LANGUAGES.get(str(lang_voice or DEFAULT_VOICE_LANGUAGE), VOICE_LANGUAGES["en"])


def summary_text(plan: dict[str, Any] | None, spec: VoiceLanguage) -> str:
    """Spoken text for a plan in one language. Drops trailing items if the text would exceed
    the Bulbul limit of 2,500 characters per request."""
    items = list((plan or {}).get("items") or [])
    if not items:
        return spec.empty
    while True:
        minutes = sum(int(item["minutes"]) for item in items)
        count = len(items)
        noun = spec.noun_one if count == 1 else spec.noun_many
        lines = [spec.header.format(count=count, noun=noun, minutes=minutes)]
        lines += [
            spec.item.format(title=str(item["title"]), minutes=int(item["minutes"]))
            for item in items
        ]
        text = " ".join(lines)
        if len(text) <= MAX_SPEECH_CHARS or len(items) == 1:
            return text[:MAX_SPEECH_CHARS]
        items = items[:-1]
