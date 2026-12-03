"""FastAPI dependencies for application services."""

from app.services.health import HealthService


def get_health_service() -> HealthService:
    """Provide the health service to API handlers."""
    return HealthService()
