"""FastAPI dependencies and explicitly mocked demo identities."""

from typing import Annotated

from fastapi import Header, Request

from app.domain.models import Actor, ActorRole
from app.services.health import HealthService
from app.services.workflow import WorkflowError, WorkflowService


def get_health_service() -> HealthService:
    """Provide the health service to API handlers."""
    return HealthService()


def get_demo_actor(
    demo_user: Annotated[str | None, Header(alias="X-Demo-User")] = None,
) -> Actor:
    """Resolve a fixed demo user; this is not authentication."""
    if demo_user == "marketing":
        return Actor(id="marketing", role=ActorRole.MARKETING)
    if demo_user == "compliance":
        return Actor(id="compliance", role=ActorRole.COMPLIANCE)
    raise WorkflowError("unauthenticated", "A valid demo user is required.", 401)


def get_workflow_service(request: Request) -> WorkflowService:
    """Initialize storage on first workflow request, independently of liveness."""
    state = request.app.state
    with state.database_lock:
        if not state.database_initialized:
            state.database.initialize()
            state.database_initialized = True
    return WorkflowService(
        state.database,
        state.review_engine_factory,
        low_confidence_threshold=state.settings.low_confidence_threshold,
    )
