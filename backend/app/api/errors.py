"""Centralized, sanitized HTTP error responses."""

import logging
import sqlite3

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.persistence.repositories import PersistenceConflictError, StaleWriteError
from app.services.workflow import ReviewFailedError, WorkflowError

logger = logging.getLogger("fcb.errors")


def register_exception_handlers(app: FastAPI) -> None:
    """Register consistent client-safe exception handlers."""

    @app.exception_handler(WorkflowError)
    async def workflow_error_handler(request: Request, exc: WorkflowError) -> JSONResponse:
        content: dict[str, str] = {"code": exc.code, "message": exc.message}
        if isinstance(exc, ReviewFailedError):
            content["submission_id"] = str(exc.submission_id)
            content["review_run_id"] = str(exc.review_id)
            content["category"] = exc.category
        return JSONResponse(status_code=exc.status_code, content=content)

    @app.exception_handler(StaleWriteError)
    @app.exception_handler(PersistenceConflictError)
    async def conflict_error_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={
                "code": "conflict",
                "message": "The requested change conflicts with existing history.",
            },
        )

    @app.exception_handler(sqlite3.DatabaseError)
    async def database_error_handler(request: Request, exc: sqlite3.DatabaseError) -> JSONResponse:
        logger.error("Persistence error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"code": "persistence_failure", "message": "A persistence error occurred."},
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": "http_error", "message": "The request could not be completed."},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"code": "invalid_input", "message": "The request contains invalid input."},
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled application error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"code": "internal_error", "message": "An internal error occurred."},
        )
