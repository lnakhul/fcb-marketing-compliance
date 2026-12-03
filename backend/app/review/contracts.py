"""Provider response and validated review-result contracts."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.models import Confidence, FindingSeverity


class ModelFinding(BaseModel):
    """Untrusted model output; further grounding checks are required."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    issue_code: str
    regulation: str
    offending_text: str | None
    explanation: str
    suggested_fix: str
    severity: FindingSeverity
    confidence: Confidence

    @field_validator("issue_code", "regulation", "explanation", "suggested_fix")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip() or len(value) > 10_000:
            raise ValueError("Text must be nonempty and at most 10000 characters.")
        return value

    @field_validator("offending_text")
    @classmethod
    def require_nonempty_evidence(cls, value: str | None) -> str | None:
        if value is not None and (not value.strip() or len(value) > 10_000):
            raise ValueError("Evidence must be nonempty and at most 10000 characters.")
        return value


class ModelReview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    findings: Annotated[tuple[ModelFinding, ...], Field(max_length=100)]


@dataclass(frozen=True)
class EvidenceSpan:
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class ReviewFinding:
    issue_code: str
    regulation: str
    offending_text: str | None
    explanation: str
    suggested_fix: str
    severity: FindingSeverity
    confidence: float
    requires_human_judgment: bool
    evidence_spans: tuple[EvidenceSpan, ...]
    source_findings: tuple[ModelFinding, ...]


class ReviewErrorCategory(StrEnum):
    INVALID_MODEL_OUTPUT = "invalid_model_output"
    PROVIDER_TIMEOUT = "provider_timeout"
    PROVIDER_RATE_LIMIT = "provider_rate_limit"
    PROVIDER_AUTHENTICATION = "provider_authentication"
    PROVIDER_FAILURE = "provider_failure"


@dataclass(frozen=True)
class ReviewMetadata:
    provider: str
    model_identifier: str
    prompt_version: str
    prompt_hash: str
    regulatory_reference_hash: str
    taxonomy_version: str
    taxonomy_hash: str
    started_at: datetime
    completed_at: datetime
    duration_ms: int
    provider_duration_ms: int
    input_tokens: int | None
    output_tokens: int | None
    low_confidence_threshold: float
    timeout_seconds: float | None
    max_retries: int | None
    temperature: float | None


@dataclass(frozen=True)
class SuccessfulReview:
    status: Literal["SUCCEEDED"]
    findings: tuple[ReviewFinding, ...]
    metadata: ReviewMetadata
    raw_output: str


@dataclass(frozen=True)
class FailedReview:
    status: Literal["FAILED"]
    error_category: ReviewErrorCategory
    error_detail: str
    metadata: ReviewMetadata
    raw_output: str | None


ReviewResult = SuccessfulReview | FailedReview
