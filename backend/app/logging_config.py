"""Structured operational logging configuration."""

import json
import logging
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    """Format application log records as JSON lines."""

    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
        )


def configure_logging(level: str) -> None:
    """Configure the application logger without changing third-party logging."""
    logger = logging.getLogger("fcb")
    logger.setLevel(level)
    logger.propagate = False
    if not any(handler.name == "fcb-json" for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler.name = "fcb-json"
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
