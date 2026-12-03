"""HTTP contracts for the human-directed compliance workflow."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.dependencies import get_demo_actor, get_workflow_service
from app.domain.models import (
    Actor,
    AuditEvent,
    DecisionOutcome,
    FeedbackAssessment,
    MarketingChannel,
    MarketingDisposition,
    ProductType,
    Submission,
)
from app.services.workflow import (
    SubmissionDetail,
    VersionComparison,
    VersionDetail,
    WorkflowService,
)

router = APIRouter()
DemoActor = Annotated[Actor, Depends(get_demo_actor)]
Service = Annotated[WorkflowService, Depends(get_workflow_service)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateSubmission(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    channel: MarketingChannel
    product_type: ProductType
    content: Annotated[str, Field(min_length=1, max_length=100_000)]

    @field_validator("title", "content")
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text must not be blank.")
        return value


class ExpectedState(RequestModel):
    expected_version: Annotated[int, Field(ge=1)]
    expected_revision: Annotated[int, Field(ge=0)]


class RevisionRequest(ExpectedState):
    content: Annotated[str, Field(min_length=1, max_length=100_000)]
    fixed_finding_ids: Annotated[list[UUID], Field(max_length=100)] = Field(default_factory=list)


class FindingResponseRequest(ExpectedState):
    disposition: MarketingDisposition
    reason: Annotated[str | None, Field(max_length=10_000)] = None


class DecisionRequest(ExpectedState):
    decision: DecisionOutcome
    comments: Annotated[str | None, Field(max_length=10_000)] = None


class FeedbackRequest(ExpectedState):
    assessment: FeedbackAssessment
    comment: Annotated[str | None, Field(max_length=10_000)] = None


@router.post("/submissions", response_model=SubmissionDetail, status_code=201)
def create_submission(
    payload: CreateSubmission,
    actor: DemoActor,
    service: Service,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> SubmissionDetail:
    return service.create_submission(
        actor,
        payload.title,
        payload.channel,
        payload.product_type,
        payload.content,
        idempotency_key,
    )


@router.get("/submissions", response_model=list[Submission])
def list_submissions(actor: DemoActor, service: Service) -> list[Submission]:
    return service.list_submissions(actor)


@router.get("/submissions/{submission_id}", response_model=SubmissionDetail)
def submission_detail(submission_id: UUID, actor: DemoActor, service: Service) -> SubmissionDetail:
    return service.get_detail(actor, submission_id)


@router.get("/submissions/{submission_id}/versions", response_model=list[VersionDetail])
def version_history(submission_id: UUID, actor: DemoActor, service: Service) -> list[VersionDetail]:
    return service.get_detail(actor, submission_id).versions


@router.get("/submissions/{submission_id}/versions/compare", response_model=VersionComparison)
def compare_versions(
    submission_id: UUID,
    actor: DemoActor,
    service: Service,
    from_version: Annotated[int, Query(ge=1)],
    to_version: Annotated[int, Query(ge=1)],
) -> VersionComparison:
    return service.compare_versions(actor, submission_id, from_version, to_version)


@router.post(
    "/submissions/{submission_id}/versions", response_model=SubmissionDetail, status_code=201
)
def revise(
    submission_id: UUID, payload: RevisionRequest, actor: DemoActor, service: Service
) -> SubmissionDetail:
    return service.revise(
        actor,
        submission_id,
        payload.expected_version,
        payload.expected_revision,
        payload.content,
        payload.fixed_finding_ids,
    )


@router.post("/submissions/{submission_id}/reviews", response_model=SubmissionDetail)
def retry_review(
    submission_id: UUID, payload: ExpectedState, actor: DemoActor, service: Service
) -> SubmissionDetail:
    return service.retry_review(
        actor, submission_id, payload.expected_version, payload.expected_revision
    )


@router.post("/findings/{finding_id}/responses", response_model=SubmissionDetail, status_code=201)
def respond(
    finding_id: UUID, payload: FindingResponseRequest, actor: DemoActor, service: Service
) -> SubmissionDetail:
    return service.respond_to_finding(
        actor,
        finding_id,
        payload.expected_version,
        payload.expected_revision,
        payload.disposition,
        payload.reason,
    )


@router.post("/submissions/{submission_id}/submit-to-compliance", response_model=SubmissionDetail)
def send_to_compliance(
    submission_id: UUID, payload: ExpectedState, actor: DemoActor, service: Service
) -> SubmissionDetail:
    return service.send_to_compliance(
        actor, submission_id, payload.expected_version, payload.expected_revision
    )


@router.post("/submissions/{submission_id}/decisions", response_model=SubmissionDetail)
def decide(
    submission_id: UUID, payload: DecisionRequest, actor: DemoActor, service: Service
) -> SubmissionDetail:
    return service.decide(
        actor,
        submission_id,
        payload.expected_version,
        payload.expected_revision,
        payload.decision,
        payload.comments,
    )


@router.post("/findings/{finding_id}/feedback", response_model=SubmissionDetail, status_code=201)
def feedback(
    finding_id: UUID, payload: FeedbackRequest, actor: DemoActor, service: Service
) -> SubmissionDetail:
    return service.feedback(
        actor,
        finding_id,
        payload.expected_version,
        payload.expected_revision,
        payload.assessment,
        payload.comment,
    )


@router.get("/submissions/{submission_id}/audit", response_model=list[AuditEvent])
def audit(submission_id: UUID, actor: DemoActor, service: Service) -> list[AuditEvent]:
    return service.audit_history(actor, submission_id)
