from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.config import Settings, get_settings
from app.errors import register_error_handlers
from app.logging_setup import configure_logging
from app.middleware import request_id_middleware
from app.ratelimit import limiter
from app.storage import build_repository


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()
    app = FastAPI(title="TaskPilot AI", version="0.1.0")
    app.state.settings = settings
    app.state.repository = build_repository(settings)
    app.state.limiter = limiter
    app.middleware("http")(request_id_middleware)
    register_error_handlers(app)
    app.include_router(auth_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
