"""Application liveness service."""

from typing import Literal


class HealthService:
    """Report application liveness without claiming dependency readiness."""

    def get_status(self) -> Literal["ok"]:
        """Return the liveness status."""
        return "ok"
