"""Typed records for submission history and human review."""

from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    model_validator,
)

NonEmptyText = Annotated[str, Field(min_length=1, max_length=10000)]
Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


def to_utc(value: datetime) -> datetime:
    """Normalize aware timestamps before storage."""
    return value.astimezone(UTC)


UTCDateTime = Annotated[AwareDatetime, AfterValidator(to_utc)]


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class UserRole(StrEnum):
    """Human roles; identity and authorization are handled by the application layer."""

    MARKETING = "MARKETING"
    COMPLIANCE = "COMPLIANCE"


class ActorRole(StrEnum):
    """Audit roles include system actions as well as human actions."""

    MARKETING = "MARKETING"
    COMPLIANCE = "COMPLIANCE"
    SYSTEM = "SYSTEM"


class SubmissionStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    AI_REVIEWED = "AI_REVIEWED"
    PENDING_COMPLIANCE = "PENDING_COMPLIANCE"
    APPROVED = "APPROVED"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"


class MarketingChannel(StrEnum):
    EMAIL = "email"
    SOCIAL = "social"
    WEB = "web"
    PRINT = "print"
    RADIO = "radio"
    MAILER = "mailer"


class ProductType(StrEnum):
    DEPOSIT = "deposit"
    LOAN = "loan"
    MORTGAGE = "mortgage"
    CREDIT_CARD = "credit_card"
    INVESTMENT = "investment"
    GENERAL = "general"


class FindingSeverity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class MarketingDisposition(StrEnum):
    ACCEPTED = "accepted"
    DISPUTED = "disputed"


class DecisionOutcome(StrEnum):
    APPROVE = "approve"
    RETURN = "return"
    REJECT = "reject"


class FeedbackAssessment(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"


class DomainRecord(BaseModel):
    """Records are immutable and reject unexpected fields."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=False)


class Actor(DomainRecord):
    id: NonEmptyText
    role: ActorRole


class Submission(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    title: NonEmptyText
    channel: MarketingChannel
    product_type: ProductType
    status: SubmissionStatus = SubmissionStatus.SUBMITTED
    current_version_number: int = Field(default=1, ge=1)
    revision: int = Field(default=0, ge=0)
    created_by: NonEmptyText
    created_at: UTCDateTime = Field(default_factory=utc_now)
    updated_at: UTCDateTime = Field(default_factory=utc_now)


class SubmissionVersion(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    submission_id: UUID
    version_number: int = Field(ge=1)
    parent_version_id: UUID | None = None
    content: Annotated[str, Field(min_length=1)]
    content_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    created_by: NonEmptyText
    created_at: UTCDateTime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_content_hash(self) -> "SubmissionVersion":
        if self.content_hash != sha256(self.content.encode("utf-8")).hexdigest():
            raise ValueError("Content hash does not match the submission version.")
        return self


class ReviewRun(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    version_id: UUID
    status: ReviewStatus
    provider: NonEmptyText
    model_identifier: NonEmptyText
    prompt_version: NonEmptyText
    regulatory_reference_version: NonEmptyText
    taxonomy_version: NonEmptyText
    started_at: UTCDateTime = Field(default_factory=utc_now)
    completed_at: UTCDateTime | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    raw_output: str | None = None
    error_category: str | None = None


class ReviewCompletion(DomainRecord):
    status: Literal[ReviewStatus.SUCCEEDED, ReviewStatus.FAILED]
    completed_at: UTCDateTime = Field(default_factory=utc_now)
    duration_ms: int = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    raw_output: str | None = None
    error_category: str | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> "ReviewCompletion":
        if self.status == ReviewStatus.SUCCEEDED and (
            self.raw_output is None
            or not self.raw_output.strip()
            or self.error_category is not None
        ):
            raise ValueError("A successful review requires raw output and no error category.")
        if self.status == ReviewStatus.FAILED and (
            not self.error_category or not self.error_category.strip()
        ):
            raise ValueError("A failed review requires an error category.")
        return self


class ComplianceFinding(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    review_run_id: UUID
    issue_code: NonEmptyText
    regulation: NonEmptyText
    offending_text: str | None = None
    explanation: NonEmptyText
    suggested_fix: NonEmptyText
    severity: FindingSeverity
    confidence: Confidence


class MarketingResponse(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    finding_id: UUID
    disposition: MarketingDisposition
    reason: str | None = None
    fixed_version_id: UUID | None = None
    actor_id: NonEmptyText
    created_at: UTCDateTime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_dispute(self) -> "MarketingResponse":
        if self.disposition == MarketingDisposition.DISPUTED and (
            self.reason is None or not self.reason.strip()
        ):
            raise ValueError("A dispute requires a meaningful reason.")
        return self


class ComplianceDecision(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    version_id: UUID
    review_run_id: UUID
    outcome: DecisionOutcome
    comments: str | None = None
    actor_id: NonEmptyText
    created_at: UTCDateTime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_return_comments(self) -> "ComplianceDecision":
        if self.outcome == DecisionOutcome.RETURN and (
            self.comments is None or not self.comments.strip()
        ):
            raise ValueError("A return requires comments.")
        return self


class ComplianceFeedback(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    finding_id: UUID
    assessment: FeedbackAssessment
    comment: str | None = None
    actor_id: NonEmptyText
    created_at: UTCDateTime = Field(default_factory=utc_now)


class AuditEvent(DomainRecord):
    id: UUID = Field(default_factory=uuid4)
    actor_id: NonEmptyText
    actor_role: ActorRole
    action: NonEmptyText
    submission_id: UUID
    version_id: UUID
    created_at: UTCDateTime = Field(default_factory=utc_now)
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
