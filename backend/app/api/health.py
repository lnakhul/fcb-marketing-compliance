"""Liveness endpoint."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import get_health_service
from app.services.health import HealthService

router = APIRouter()


class HealthResponse(BaseModel):
    """Liveness response; it does not verify external dependencies."""

    status: Literal["ok"]


@router.get("/health", response_model=HealthResponse)
def health(
    health_service: Annotated[HealthService, Depends(get_health_service)],
) -> HealthResponse:
    """Return application liveness."""
    return HealthResponse(status=health_service.get_status())
