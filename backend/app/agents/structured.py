import logging
from typing import Any, TypeVar

from pydantic import BaseModel

from app.errors import SarvamError
from app.sarvam.client import SarvamClient

logger = logging.getLogger("app.agents")

T = TypeVar("T", bound=BaseModel)

# One attempt, then one retry after a schema failure (R2.5).
SCHEMA_ATTEMPTS = 2
SCHEMA_RETRY_NOTE = (
    "Your last reply did not match the required JSON format. "
    "Reply again with only the JSON object, using the exact keys and types requested."
)
SCHEMA_FAILURE_MESSAGE = "The AI returned an unexpected format. Nothing was saved. Try again."


def extract_json_object(reply: str) -> str:
    """Return the outermost JSON object in a reply, dropping code fences and any prose."""
    start = reply.find("{")
    end = reply.rfind("}")
    if start == -1 or end < start:
        return reply
    return reply[start : end + 1]


def structured_chat(
    client: SarvamClient,
    messages: list[dict[str, Any]],
    *,
    model: str,
    schema: type[T],
    max_tokens: int | None = None,
) -> T:
    """Ask the model for JSON and validate it against `schema`.

    A reply that fails validation gets one retry with a correction note. If the retry also
    fails, the function raises SarvamError and the caller saves nothing.
    """
    conversation = list(messages)
    for attempt in range(1, SCHEMA_ATTEMPTS + 1):
        reply = client.chat(conversation, model=model, max_tokens=max_tokens)
        try:
            return schema.model_validate_json(extract_json_object(reply))
        except ValueError:  # pydantic's ValidationError is a ValueError
            # The reply text is left out of the log on purpose: it can hold user content.
            logger.warning(
                "sarvam_schema_mismatch",
                extra={"fields": {"model": model, "attempt": attempt}},
            )
            conversation = [
                *conversation,
                {"role": "assistant", "content": reply},
                {"role": "user", "content": SCHEMA_RETRY_NOTE},
            ]
    raise SarvamError(SCHEMA_FAILURE_MESSAGE)
