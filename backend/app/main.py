"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.health import router as health_router
from app.config import Settings, get_settings
from app.logging_config import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create an independently configurable application instance."""
    application_settings = settings if settings is not None else get_settings()
    configure_logging(application_settings.log_level)
    app = FastAPI(title="FCB Marketing Compliance Pre-Review")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=application_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "If-Match"],
    )
    register_exception_handlers(app)
    app.include_router(health_router, prefix="/api")
    return app
