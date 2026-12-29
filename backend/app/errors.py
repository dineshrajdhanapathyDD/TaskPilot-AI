import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")


class AppError(Exception):
    status_code = 500
    code = "internal_error"
    default_message = "Something went wrong."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"
    default_message = "The request is invalid."


class NotFound(AppError):
    status_code = 404
    code = "not_found"
    default_message = "Not found."


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"
    default_message = "Sign in to continue."


class BadRequest(AppError):
    status_code = 400
    code = "bad_request"
    default_message = "The request is invalid."


class Gone(AppError):
    status_code = 410
    code = "gone"
    default_message = "This endpoint is unavailable."


class PayloadTooLarge(AppError):
    status_code = 413
    code = "payload_too_large"
    default_message = "The file is too large."


class UnsupportedMediaType(AppError):
    status_code = 415
    code = "unsupported_media_type"
    default_message = "That file type is not supported."


class StorageError(AppError):
    status_code = 500
    code = "storage_error"
    default_message = "Could not save your account. Try again."

class Conflict(AppError):
    status_code = 409
    code = "conflict"
    default_message = "That record already exists."


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"
    default_message = "Too many attempts. Try again later."


class InvalidTransition(AppError):
    status_code = 409
    code = "invalid_transition"
    default_message = "That status change is not allowed."


class ToolError(AppError):
    status_code = 500
    code = "tool_error"
    default_message = "A tool failed to complete."


class SarvamError(AppError):
    status_code = 502
    code = "sarvam_error"
    default_message = "The AI service request failed. Try again."


_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    410: "gone",
}


def _error_body(request: Request, code: str, message: str) -> dict[str, object]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": getattr(request.state, "request_id", None),
        }
    }


async def _app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_body(request, exc.code, exc.message),
    )


async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Field details are left out on purpose: they can echo passwords or audio metadata.
    return JSONResponse(
        status_code=422,
        content=_error_body(request, "validation_error", "The request is invalid."),
    )


async def _http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_CODES.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else "The request failed."
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_body(request, code, message),
    )


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content=_error_body(request, "rate_limited", RateLimited.default_message),
    )


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "unhandled_error",
        exc_info=exc,
        extra={"fields": {"path": request.url.path, "error_type": type(exc).__name__}},
    )
    return JSONResponse(
        status_code=500,
        content=_error_body(request, "internal_error", "Something went wrong."),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_handler)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
