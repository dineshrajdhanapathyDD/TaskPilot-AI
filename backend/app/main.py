from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.executions import router as executions_router
from app.api.goals import router as goals_router
from app.api.intake import router as intake_router
from app.api.planner import router as planner_router
from app.api.settings import router as settings_router
from app.api.tasks import router as tasks_router
from app.api.voice import router as voice_router
from app.config import Settings, get_settings
from app.errors import register_error_handlers
from app.logging_setup import configure_logging
from app.middleware import request_id_middleware
from app.ratelimit import limiter
from app.sarvam.client import SarvamClient
from app.sarvam.usage import build_usage_store
from app.storage import build_repository


def create_app(settings: Settings | None = None, sarvam: SarvamClient | None = None) -> FastAPI:
    """Build the app. Tests pass `sarvam` with a fake HTTP layer. Without it, the client is
    built from settings when SARVAM_API_KEY is set."""
    settings = settings or get_settings()
    configure_logging()
    app = FastAPI(title="TaskPilot AI", version="0.1.0")
    app.state.settings = settings
    app.state.repository = build_repository(settings)
    usage = build_usage_store(settings)
    app.state.usage = usage
    if sarvam is None and settings.sarvam_api_key.get_secret_value():
        sarvam = SarvamClient.from_settings(settings, usage=usage)
    app.state.sarvam = sarvam
    app.state.limiter = limiter
    app.middleware("http")(request_id_middleware)
    # Only the configured frontend origin may call the API from a browser (design section 12).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "PUT", "PATCH"],
        allow_headers=["X-Demo-Session", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    register_error_handlers(app)
    app.include_router(auth_router)
    app.include_router(intake_router)
    app.include_router(goals_router)
    app.include_router(executions_router)
    app.include_router(planner_router)
    app.include_router(tasks_router)
    app.include_router(dashboard_router)
    app.include_router(voice_router)
    app.include_router(settings_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
