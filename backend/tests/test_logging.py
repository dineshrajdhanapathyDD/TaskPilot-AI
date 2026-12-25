import io
import json
import logging

from app.logging_setup import JsonFormatter, redact, register_secret, request_id_var

SECRET = "sk-test-redaction-value-987"


def _capture(logger_name: str) -> tuple[logging.Logger, io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger(logger_name)
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    return logger, stream


def test_formatter_writes_json_with_request_id() -> None:
    logger, stream = _capture("test.json")
    token = request_id_var.set("req-123456")
    try:
        logger.info("hello", extra={"fields": {"model": "sarvam-105b"}})
    finally:
        request_id_var.reset(token)
    line = json.loads(stream.getvalue().strip())
    assert line["message"] == "hello"
    assert line["request_id"] == "req-123456"
    assert line["model"] == "sarvam-105b"


def test_registered_secret_is_masked_in_log_lines() -> None:
    register_secret(SECRET)
    logger, stream = _capture("test.secret")
    logger.info(f"calling with key {SECRET}")
    assert SECRET not in stream.getvalue()
    assert "[REDACTED]" in stream.getvalue()


def test_header_style_secrets_are_masked() -> None:
    assert redact("api-subscription-key: abc123xyz") == "api-subscription-key: [REDACTED]"
    assert redact("Authorization: Bearer abc.def.ghi") == "Authorization: [REDACTED]"


def test_non_secret_fields_are_kept() -> None:
    assert redact("max_tokens: 20") == "max_tokens: 20"
