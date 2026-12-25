import logging
import time
from collections.abc import Callable, Sequence
from typing import Any
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError
from app.config import Settings
from app.errors import SarvamError
from app.logging_setup import register_secret
logger = logging.getLogger("app.sarvam")
# Two retries after the first attempt: 3 attempts in total.
DEFAULT_RETRY_DELAYS: tuple[float, ...] = (1.0, 2.0)
PRISM_MODEL = "sarvam-prism"
# Prism retries only these statuses (design section Prism decisions).
PRISM_RETRY_STATUSES = frozenset({429, 502, 503})
def _is_retryable(status: object) -> bool:
    return status == 429 or (isinstance(status, int) and 500 <= status <= 599)
def _is_prism_retryable(status: object) -> bool:
    return status in PRISM_RETRY_STATUSES
class SarvamClient:
    """The only module that talks to the sarvamai SDK.
    The SDK's own retries are turned off, so the backoff policy here is the only one.
    Logs hold the model, status, latency and attempt number. They never hold the key,
    the prompt, or the reply.
    """
    def __init__(
        self,
        api_key: str,
        *,
        sdk: Any | None = None,
        retry_delays: Sequence[float] = DEFAULT_RETRY_DELAYS,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key:
            raise SarvamError("SARVAM_API_KEY is not set.")
        register_secret(api_key)
        self._sdk = sdk if sdk is not None else SarvamAI(api_subscription_key=api_key)
        self._retry_delays = tuple(retry_delays)
        self._sleep = sleep
    @classmethod
    def from_settings(cls, settings: Settings) -> "SarvamClient":
        return cls(settings.sarvam_api_key.get_secret_value())
    def chat(self, messages: Sequence[dict[str, str]], *, model: str) -> str:
        response = self._call(
            model,
            lambda: self._sdk.chat.completions(
                messages=list(messages),
                model=model,
                request_options={"max_retries": 0},
            ),
            _is_retryable,
        )
        return self._reply_text(response)
    def decide(
        self,
        state: Any,
        questions: dict[str, dict[str, Any]],
    ) -> dict[str, tuple[str, dict[str, float]]]:
        """Answer Prism choice questions about one state.
        Returns {question_id: (chosen option, probability for every option)}.
        """
        response = self._call(
            PRISM_MODEL,
            lambda: self._sdk.decisions.create(
                model=PRISM_MODEL,
                state=state,
                questions=questions,
                request_options={"max_retries": 0},
            ),
            _is_prism_retryable,
        )
        return self._decision_answers(response, questions)
    def _call(
        self,
        model: str,
        invoke: Callable[[], Any],
        retryable: Callable[[object], bool],
    ) -> Any:
        attempts = len(self._retry_delays) + 1
        for attempt in range(1, attempts + 1):
            started = time.monotonic()
            try:
                response = invoke()
            except ApiError as exc:
                self._log_call(model, started, exc.status_code, attempt)
                if retryable(exc.status_code) and attempt < attempts:
                    self._sleep(self._retry_delays[attempt - 1])
                    continue
                raise SarvamError() from None
            except Exception as exc:  # timeouts and connection errors are not retried
                self._log_call(model, started, type(exc).__name__, attempt)
                raise SarvamError() from None
            self._log_call(model, started, "ok", attempt)
            return response
        raise SarvamError()  # not reached: the loop always returns or raises
    @staticmethod
    def _reply_text(response: Any) -> str:
        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError):
            content = None
        if not isinstance(content, str) or not content.strip():
            raise SarvamError("The AI service returned an empty reply.")
        return content
    @staticmethod
    def _decision_answers(
        response: Any,
        questions: dict[str, dict[str, Any]],
    ) -> dict[str, tuple[str, dict[str, float]]]:
        try:
            answers = response.answers
            result: dict[str, tuple[str, dict[str, float]]] = {}
            for question_id in questions:
                answer = answers[question_id]
                if getattr(answer, "type", None) != "choice":
                    raise SarvamError()
                result[question_id] = (
                    str(answer.choice),
                    {str(key): float(value) for key, value in answer.probabilities.items()},
                )
        except (AttributeError, KeyError, TypeError, ValueError):
            raise SarvamError("The AI service returned an unexpected decision.") from None
        return result
    @staticmethod
    def _log_call(model: str, started: float, status: object, attempt: int) -> None:
        latency_ms = round((time.monotonic() - started) * 1000)
        fields = {
            "model": model,
            "status": status,
            "latency_ms": latency_ms,
            "attempt": attempt,
        }
        if status == "ok":
            logger.info("sarvam_call", extra={"fields": fields})
        else:
            logger.warning("sarvam_call_failed", extra={"fields": fields})
