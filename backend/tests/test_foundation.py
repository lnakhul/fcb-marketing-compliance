"""Behavioral tests for application initialization and HTTP boundaries."""

import asyncio
import json
import logging
from typing import Literal

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
from pytest import MonkeyPatch
from starlette.types import Message, Receive, Scope, Send

from app.api.body_limit import MAX_REQUEST_BODY_BYTES, RequestBodyLimit
from app.api.dependencies import get_health_service
from app.config import Settings
from app.logging_config import JsonFormatter
from app.main import create_app
from app.services.health import HealthService


def test_health_endpoint_uses_injected_service() -> None:
    class TestHealthService(HealthService):
        was_called = False

        def get_status(self) -> Literal["ok"]:
            self.was_called = True
            return "ok"

    app = create_app(Settings())
    service = TestHealthService()
    app.dependency_overrides[get_health_service] = lambda: service
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert service.was_called


def test_health_reports_liveness() -> None:
    with TestClient(create_app(Settings())) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_are_loaded_from_environment(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("FCB_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("FCB_DATABASE_PATH", "/tmp/example.sqlite3")
    settings = Settings()
    assert settings.log_level == "DEBUG"
    assert str(settings.database_path) == "/tmp/example.sqlite3"


def test_invalid_log_level_fails_configuration(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("FCB_LOG_LEVEL", "NOT_A_LEVEL")
    with pytest.raises(ValidationError):
        Settings()


def test_errors_are_consistent_and_sanitized() -> None:
    app = create_app(Settings())

    class Payload(BaseModel):
        count: int

    @app.post("/test-validation")
    def validate(payload: Payload) -> Payload:
        return payload

    @app.get("/test-http-error")
    def raise_http_error() -> None:
        raise HTTPException(status_code=403, detail="private detail")

    @app.get("/test-unexpected")
    def raise_unexpected_error() -> None:
        raise RuntimeError("private detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        invalid = client.post("/test-validation", json={"count": "invalid"})
        denied = client.get("/test-http-error")
        failed = client.get("/test-unexpected")
        missing = client.get("/missing")

    assert (invalid.status_code, invalid.json()["code"]) == (422, "invalid_input")
    assert (denied.status_code, denied.json()["code"]) == (403, "http_error")
    assert (failed.status_code, failed.json()["code"]) == (500, "internal_error")
    assert (missing.status_code, missing.json()["code"]) == (404, "http_error")
    assert "private detail" not in denied.text + failed.text


def test_cors_is_restricted_to_configured_origins() -> None:
    app = create_app(Settings(cors_origins=["http://localhost:5173"]))
    with TestClient(app) as client:
        allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        denied = client.get("/api/health", headers={"Origin": "https://example.com"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers


def test_log_records_are_json() -> None:
    record = logging.LogRecord("fcb.test", logging.INFO, __file__, 1, "Event %s", ("ready",), None)
    event = json.loads(JsonFormatter().format(record))
    assert event["level"] == "INFO"
    assert event["message"] == "Event ready"
    assert event["timestamp"].endswith("+00:00")


def test_large_declared_request_is_rejected_before_application_parsing() -> None:
    app = create_app(Settings())
    with TestClient(app) as client:
        response = client.post(
            "/api/submissions",
            content=b"{}",
            headers={
                "Content-Length": str(MAX_REQUEST_BODY_BYTES + 1),
                "Origin": "http://localhost:5173",
            },
        )
    assert response.status_code == 413
    assert response.json()["code"] == "request_too_large"
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_chunked_request_body_is_bounded_even_without_content_length() -> None:
    async def run(chunks: list[bytes]) -> tuple[list[Message], list[bytes]]:
        sent: list[Message] = []
        delivered: list[bytes] = []
        incoming = iter(
            [
                {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
                for index, chunk in enumerate(chunks)
            ]
        )

        async def receive() -> Message:
            return next(incoming)

        async def send(message: Message) -> None:
            sent.append(message)

        async def application(scope: Scope, receive: Receive, send: Send) -> None:
            delivered.append((await receive())["body"])
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        scope: Scope = {"type": "http", "headers": []}
        await RequestBodyLimit(application)(scope, receive, send)
        return sent, delivered

    sent, delivered = asyncio.run(run([b"a" * MAX_REQUEST_BODY_BYTES, b"b"]))
    assert sent[0]["status"] == 413
    assert delivered == []
    sent, delivered = asyncio.run(run([b"a", b"b"]))
    assert sent[0]["status"] == 204
    assert delivered == [b"ab"]
