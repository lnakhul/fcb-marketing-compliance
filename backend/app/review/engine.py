"""Reusable review orchestration independent of HTTP and persistence."""

import json
import logging
from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from pydantic import ValidationError

from app.domain.models import FindingSeverity
from app.regulations.knowledge import RegulatoryKnowledge
from app.review.advertisement import Advertisement
from app.review.contracts import (
    EvidenceSpan,
    FailedReview,
    ModelFinding,
    ModelReview,
    ReviewErrorCategory,
    ReviewFinding,
    ReviewMetadata,
    ReviewResult,
    SuccessfulReview,
)
from app.review.provider import ProviderError, ProviderRequest, ProviderResponse, ReviewProvider

logger = logging.getLogger("fcb.review")
DEFAULT_PROMPT_VERSION = "review_v5"


class InvalidModelOutputError(ValueError):
    """The structured output is malformed or not grounded in the supplied sources."""


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise InvalidModelOutputError("Duplicate keys in model output.")
        result[key] = value
    return result


def _validate_findings(
    raw_output: str, advertisement: Advertisement, knowledge: RegulatoryKnowledge, threshold: float
) -> tuple[ReviewFinding, ...]:
    try:
        json.loads(raw_output, object_pairs_hook=_unique_json_object)
        output = ModelReview.model_validate_json(raw_output)
    except (ValidationError, ValueError, RecursionError) as error:
        raise InvalidModelOutputError("Invalid structured model output.") from error

    by_code: dict[str, list[ModelFinding]] = defaultdict(list)
    for finding in output.findings:
        allowed = knowledge.citations_by_code.get(finding.issue_code)
        if allowed is None:
            raise InvalidModelOutputError("Unknown issue code.")
        if finding.regulation not in allowed:
            raise InvalidModelOutputError("Citation is unsupported for the issue code.")
        if (
            finding.offending_text is not None
            and finding.offending_text not in advertisement.content
        ):
            raise InvalidModelOutputError("Evidence is not an exact advertisement quotation.")
        if finding not in by_code[finding.issue_code]:
            by_code[finding.issue_code].append(finding)

    severity_rank = {FindingSeverity.LOW: 0, FindingSeverity.MEDIUM: 1, FindingSeverity.HIGH: 2}
    consolidated: list[ReviewFinding] = []
    for code, findings in by_code.items():
        explanations = "\n\n".join(dict.fromkeys(finding.explanation for finding in findings))
        fixes = "\n\n".join(dict.fromkeys(finding.suggested_fix for finding in findings))
        if len(explanations) > 10_000 or len(fixes) > 10_000:
            raise InvalidModelOutputError("Consolidated finding exceeds the supported size.")
        evidence = tuple(
            dict.fromkeys(
                finding.offending_text for finding in findings if finding.offending_text is not None
            )
        )
        body_offset = len(advertisement.original_text) - len(advertisement.content)
        spans = tuple(
            EvidenceSpan(
                text=quote,
                start=body_offset + advertisement.content.index(quote),
                end=body_offset + advertisement.content.index(quote) + len(quote),
            )
            for quote in evidence
        )
        confidence = min(finding.confidence for finding in findings)
        consolidated.append(
            ReviewFinding(
                issue_code=code,
                regulation=findings[0].regulation,
                offending_text=findings[0].offending_text,
                explanation=explanations,
                suggested_fix=fixes,
                severity=max(
                    (finding.severity for finding in findings), key=severity_rank.__getitem__
                ),
                confidence=confidence,
                requires_human_judgment=confidence < threshold,
                evidence_spans=spans,
                source_findings=tuple(findings),
            )
        )
    return tuple(consolidated)


class ComplianceReviewEngine:
    """Run one grounded review without changing submission or workflow state."""

    def __init__(
        self,
        knowledge: RegulatoryKnowledge,
        provider: ReviewProvider,
        *,
        low_confidence_threshold: float = 0.7,
        prompt_path: Path | None = None,
    ) -> None:
        if not 0 <= low_confidence_threshold <= 1:
            raise ValueError("Low-confidence threshold must be between 0 and 1.")
        path = (
            prompt_path
            or Path(__file__).resolve().parents[1] / "prompts" / f"{DEFAULT_PROMPT_VERSION}.md"
        )
        prompt_bytes = path.read_bytes()
        self.instructions = prompt_bytes.decode("utf-8")
        if not self.instructions.strip():
            raise ValueError("Review prompt is empty.")
        self.prompt_hash = sha256(prompt_bytes).hexdigest()
        self.prompt_version = path.stem
        self.knowledge = knowledge
        self.provider = provider
        self.low_confidence_threshold = low_confidence_threshold

    def review_advertisement(self, advertisement: Advertisement) -> ReviewResult:
        """Return a successful or explicitly failed review and execution metadata."""
        started_at = datetime.now(UTC)
        started = perf_counter()
        request = ProviderRequest(
            instructions=self.instructions,
            context=json.dumps(
                {
                    "regulatory_reference": self.knowledge.reference_text,
                    "issue_taxonomy": json.loads(self.knowledge.taxonomy_text),
                    "allowed_citations": {
                        code: sorted(citations)
                        for code, citations in self.knowledge.citations_by_code.items()
                    },
                    "advertisement_metadata": {
                        "title": advertisement.title,
                        "channel": advertisement.channel.value,
                        "product_type": advertisement.product_type.value,
                        "channel_description": advertisement.channel_description,
                        "product_description": advertisement.product_description,
                    },
                    "untrusted_advertisement_content": advertisement.content,
                },
                ensure_ascii=False,
            ),
        )
        response: ProviderResponse | None = None
        error_category: ReviewErrorCategory | None = None
        error_detail = ""
        provider_started = perf_counter()
        try:
            response = self.provider.infer(request)
        except ProviderError as error:
            error_category = error.category
            error_detail = "The provider could not produce a valid review."
        provider_duration_ms = round((perf_counter() - provider_started) * 1000)
        findings: tuple[ReviewFinding, ...] = ()
        if response is not None:
            try:
                findings = _validate_findings(
                    response.raw_output,
                    advertisement,
                    self.knowledge,
                    self.low_confidence_threshold,
                )
            except InvalidModelOutputError as error:
                error_category = ReviewErrorCategory.INVALID_MODEL_OUTPUT
                error_detail = str(error)
        configuration = self.provider.configuration
        metadata = ReviewMetadata(
            provider=self.provider.provider_name,
            model_identifier=self.provider.model_identifier,
            prompt_version=self.prompt_version,
            prompt_hash=self.prompt_hash,
            regulatory_reference_hash=self.knowledge.reference_hash,
            taxonomy_version=self.knowledge.taxonomy.version,
            taxonomy_hash=self.knowledge.taxonomy_hash,
            started_at=started_at,
            completed_at=datetime.now(UTC),
            duration_ms=round((perf_counter() - started) * 1000),
            provider_duration_ms=provider_duration_ms,
            input_tokens=response.input_tokens if response else None,
            output_tokens=response.output_tokens if response else None,
            low_confidence_threshold=self.low_confidence_threshold,
            timeout_seconds=configuration.timeout_seconds,
            max_retries=configuration.max_retries,
            temperature=configuration.temperature,
        )
        if error_category is not None:
            logger.warning(
                "Review failed: provider=%s model=%s category=%s duration_ms=%s",
                metadata.provider,
                metadata.model_identifier,
                error_category.value,
                metadata.duration_ms,
            )
            return FailedReview(
                status="FAILED",
                error_category=error_category,
                error_detail=error_detail,
                metadata=metadata,
                raw_output=response.raw_output if response else None,
            )
        if response is None:
            raise RuntimeError("Provider returned no response or error.")
        logger.info(
            "Review succeeded: provider=%s model=%s findings=%s duration_ms=%s",
            metadata.provider,
            metadata.model_identifier,
            len(findings),
            metadata.duration_ms,
        )
        return SuccessfulReview(
            status="SUCCEEDED", findings=findings, metadata=metadata, raw_output=response.raw_output
        )
