"""FastAPI application factory."""

from functools import lru_cache
from threading import Lock

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.body_limit import RequestBodyLimit
from app.api.errors import register_exception_handlers
from app.api.health import router as health_router
from app.api.workflow import router as workflow_router
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.persistence.database import Database
from app.review.factory import create_review_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create an independently configurable application instance."""
    application_settings = settings if settings is not None else get_settings()
    configure_logging(application_settings.log_level)
    app = FastAPI(title="FCB Marketing Compliance Pre-Review")
    app.state.settings = application_settings
    app.state.database = Database(application_settings.database_path)
    app.state.database_lock = Lock()
    app.state.database_initialized = False
    app.state.review_engine_factory = lru_cache(maxsize=1)(
        lambda: create_review_engine(application_settings)
    )
    app.add_middleware(RequestBodyLimit)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=application_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "If-Match", "X-Demo-User", "Idempotency-Key"],
    )
    register_exception_handlers(app)
    app.include_router(health_router, prefix="/api")
    app.include_router(workflow_router, prefix="/api")
    return app
