"""Deterministic, role-separated submission and Compliance workflow."""

import difflib
import json
import logging
import re
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from time import perf_counter
from uuid import UUID

from pydantic import BaseModel

from app.domain.models import (
    Actor,
    ActorRole,
    AuditEvent,
    ComplianceDecision,
    ComplianceFeedback,
    ComplianceFinding,
    DecisionOutcome,
    FeedbackAssessment,
    FindingSeverity,
    MarketingChannel,
    MarketingDisposition,
    MarketingResponse,
    ProductType,
    ReviewCompletion,
    ReviewRun,
    ReviewStatus,
    Submission,
    SubmissionStatus,
    SubmissionVersion,
)
from app.persistence.database import Database
from app.persistence.repositories import Repositories
from app.regulations.knowledge import RegulatoryKnowledgeError
from app.review.advertisement import AdvertisementInputError, normalize_advertisement
from app.review.contracts import FailedReview, SuccessfulReview
from app.review.engine import ComplianceReviewEngine

logger = logging.getLogger("fcb.workflow")
SYSTEM_ACTOR = Actor(id="review-engine", role=ActorRole.SYSTEM)


class WorkflowError(Exception):
    """A safe, explicitly categorized workflow error."""

    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class ReviewFailedError(WorkflowError):
    def __init__(self, submission_id: UUID, review_id: UUID, category: str) -> None:
        status = (
            504
            if category == "provider_timeout"
            else 503
            if category == "provider_rate_limit"
            else 502
        )
        if category == "internal_failure":
            status = 500
        super().__init__("review_failed", "The AI review failed; retry is available.", status)
        self.submission_id = submission_id
        self.review_id = review_id
        self.category = category


class FindingDetail(BaseModel):
    finding: ComplianceFinding
    requires_human_judgment: bool
    responses: list[MarketingResponse]
    feedback: list[ComplianceFeedback]


class ReviewDetail(BaseModel):
    id: UUID
    version_id: UUID
    status: ReviewStatus
    provider: str
    model_identifier: str
    prompt_version: str
    regulatory_reference_version: str
    taxonomy_version: str
    started_at: datetime
    completed_at: datetime | None
    duration_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    error_category: str | None
    findings: list[FindingDetail]


class VersionDetail(BaseModel):
    version: SubmissionVersion
    reviews: list[ReviewDetail]
    decisions: list[ComplianceDecision]


class SubmissionDetail(BaseModel):
    submission: Submission
    versions: list[VersionDetail]


class VersionComparison(BaseModel):
    from_version: int
    to_version: int
    unified_diff: str


def _require_role(actor: Actor, role: ActorRole) -> None:
    if actor.role != role:
        raise WorkflowError("forbidden", "This action is not permitted for your role.", 403)


def _submission(repositories: Repositories, submission_id: UUID, actor: Actor) -> Submission:
    submission = repositories.submissions.get(submission_id)
    if submission is None or (
        actor.role == ActorRole.MARKETING and submission.created_by != actor.id
    ):
        raise WorkflowError("not_found", "Submission not found.", 404)
    if actor.role == ActorRole.COMPLIANCE and submission.status == SubmissionStatus.SUBMITTED:
        raise WorkflowError("not_found", "Submission not found.", 404)
    return submission


def _current_version(repositories: Repositories, submission: Submission) -> SubmissionVersion:
    versions = repositories.submissions.list_versions(submission.id)
    for version in versions:
        if version.version_number == submission.current_version_number:
            return version
    raise RuntimeError("Submission has no current version.")


def _check_expected(submission: Submission, expected_version: int, expected_revision: int) -> None:
    if (
        submission.current_version_number != expected_version
        or submission.revision != expected_revision
    ):
        raise WorkflowError("stale_update", "The submission has changed; reload it.", 409)


def _require_status(submission: Submission, *statuses: SubmissionStatus) -> None:
    if submission.status not in statuses:
        raise WorkflowError(
            "invalid_transition", "This action is not valid in the current state.", 409
        )


def _latest_review(repositories: Repositories, version: SubmissionVersion) -> ReviewRun | None:
    reviews = repositories.reviews.list_for_version(version.id)
    return reviews[-1] if reviews else None


def _current_successful_review(repositories: Repositories, version: SubmissionVersion) -> ReviewRun:
    review = _latest_review(repositories, version)
    if review is None or review.status != ReviewStatus.SUCCEEDED:
        raise WorkflowError("review_required", "A successful current review is required.", 409)
    return review


def _existing_request(
    repositories: Repositories, actor: Actor, key: str | None, request_hash: str
) -> UUID | None:
    if key is None:
        return None
    existing = repositories.submissions.get_request(actor.id, key)
    if existing is None:
        return None
    submission_id, prior_hash = existing
    if prior_hash != request_hash:
        raise WorkflowError("idempotency_conflict", "This key was used for different input.", 409)
    return submission_id


def _finding_origin(
    repositories: Repositories, finding_id: UUID, actor: Actor
) -> tuple[Submission, SubmissionVersion, ReviewRun, ComplianceFinding]:
    finding = repositories.reviews.get_finding(finding_id)
    if finding is None:
        raise WorkflowError("not_found", "Finding not found.", 404)
    review = repositories.reviews.get(finding.review_run_id)
    version = repositories.submissions.get_version(review.version_id) if review else None
    if review is None or version is None:
        raise RuntimeError("Finding history is inconsistent.")
    return _submission(repositories, version.submission_id, actor), version, review, finding


class WorkflowService:
    """Enforce workflow policy around short, atomic repository transactions."""

    def __init__(
        self,
        database: Database,
        engine_factory: Callable[[], ComplianceReviewEngine],
        *,
        low_confidence_threshold: float = 0.7,
    ) -> None:
        self.database = database
        self.engine_factory = engine_factory
        self.low_confidence_threshold = low_confidence_threshold

    def _engine(self) -> ComplianceReviewEngine:
        try:
            return self.engine_factory()
        except (ValueError, RegulatoryKnowledgeError, OSError) as error:
            raise WorkflowError(
                "review_unavailable", "The review service is not configured or available.", 503
            ) from error

    def _start_review(
        self,
        repositories: Repositories,
        submission: Submission,
        version: SubmissionVersion,
        expected_revision: int,
        engine: ComplianceReviewEngine,
    ) -> ReviewRun:
        review = ReviewRun(
            version_id=version.id,
            status=ReviewStatus.RUNNING,
            provider=engine.provider.provider_name,
            model_identifier=engine.provider.model_identifier,
            prompt_version=engine.prompt_version,
            regulatory_reference_version=engine.knowledge.reference_hash,
            taxonomy_version=engine.knowledge.taxonomy.version,
        )
        repositories.reviews.start(
            submission.id,
            review,
            SYSTEM_ACTOR,
            expected_revision,
            execution_metadata={
                "prompt_hash": engine.prompt_hash,
                "taxonomy_hash": engine.knowledge.taxonomy_hash,
                "low_confidence_threshold": engine.low_confidence_threshold,
                "timeout_seconds": engine.provider.configuration.timeout_seconds,
                "max_retries": engine.provider.configuration.max_retries,
                "temperature": engine.provider.configuration.temperature,
            },
        )
        return review

    def _execute_review(
        self,
        engine: ComplianceReviewEngine,
        submission: Submission,
        version: SubmissionVersion,
        review: ReviewRun,
    ) -> None:
        started = perf_counter()
        try:
            advertisement = normalize_advertisement(
                version.content,
                title=submission.title,
                channel=submission.channel.value,
                product_type=submission.product_type.value,
            )
            result = engine.review_advertisement(advertisement)
        except Exception as error:
            # Preserve an explicit failed attempt even for an unexpected inference failure.
            logger.error("Review %s failed internally: %s", review.id, type(error).__name__)
            completion = ReviewCompletion(
                status=ReviewStatus.FAILED,
                duration_ms=round((perf_counter() - started) * 1000),
                error_category="internal_failure",
            )
            findings: list[ComplianceFinding] = []
            category: str | None = "internal_failure"
        else:
            completion = ReviewCompletion(
                status=ReviewStatus.SUCCEEDED
                if isinstance(result, SuccessfulReview)
                else ReviewStatus.FAILED,
                completed_at=result.metadata.completed_at,
                duration_ms=result.metadata.duration_ms,
                input_tokens=result.metadata.input_tokens,
                output_tokens=result.metadata.output_tokens,
                raw_output=result.raw_output,
                error_category=result.error_category.value
                if isinstance(result, FailedReview)
                else None,
            )
            findings = (
                [
                    ComplianceFinding(
                        review_run_id=review.id,
                        issue_code=finding.issue_code,
                        regulation=finding.regulation,
                        offending_text=finding.offending_text,
                        explanation=finding.explanation,
                        suggested_fix=finding.suggested_fix,
                        severity=finding.severity,
                        confidence=finding.confidence,
                    )
                    for finding in result.findings
                ]
                if isinstance(result, SuccessfulReview)
                else []
            )
            category = completion.error_category

        with self.database.transaction() as repositories:
            current = repositories.submissions.get(submission.id)
            if current is None:
                raise RuntimeError("Review submission disappeared.")
            revision = repositories.reviews.complete(
                submission.id, review.id, completion, findings, SYSTEM_ACTOR, current.revision
            )
            if (
                completion.status == ReviewStatus.SUCCEEDED
                and current.current_version_number == version.version_number
                and current.status == SubmissionStatus.SUBMITTED
            ):
                repositories.submissions.update_status(
                    submission.id, version.id, SubmissionStatus.AI_REVIEWED, SYSTEM_ACTOR, revision
                )
        if category is not None:
            raise ReviewFailedError(submission.id, review.id, category)

    def create_submission(
        self,
        actor: Actor,
        title: str,
        channel: MarketingChannel,
        product_type: ProductType,
        content: str,
        idempotency_key: str | None = None,
    ) -> SubmissionDetail:
        _require_role(actor, ActorRole.MARKETING)
        try:
            normalize_advertisement(
                content, title=title, channel=channel.value, product_type=product_type.value
            )
        except AdvertisementInputError as error:
            raise WorkflowError("invalid_input", str(error), 422) from error
        if idempotency_key is not None and not re.fullmatch(
            r"[A-Za-z0-9._:-]{1,128}", idempotency_key
        ):
            raise WorkflowError("invalid_input", "The idempotency key is invalid.", 422)
        request_hash = sha256(
            json.dumps(
                {
                    "title": title.strip(),
                    "channel": channel.value,
                    "product_type": product_type.value,
                    "content": content,
                },
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        if idempotency_key is not None:
            with self.database.read() as repositories:
                existing_id = _existing_request(repositories, actor, idempotency_key, request_hash)
            if existing_id is not None:
                return self._replay_submission(actor, existing_id)
        engine = self._engine()
        submission = Submission(
            title=title.strip(), channel=channel, product_type=product_type, created_by=actor.id
        )
        version = SubmissionVersion(
            submission_id=submission.id,
            version_number=1,
            content=content,
            content_hash=sha256(content.encode("utf-8")).hexdigest(),
            created_by=actor.id,
        )
        with self.database.transaction() as repositories:
            existing_id = _existing_request(repositories, actor, idempotency_key, request_hash)
            if existing_id is None:
                repositories.submissions.create(submission, version, actor)
                if idempotency_key is not None:
                    repositories.submissions.record_request(
                        actor.id, idempotency_key, request_hash, submission.id
                    )
                review = self._start_review(repositories, submission, version, 0, engine)
        if existing_id is not None:
            return self._replay_submission(actor, existing_id)
        self._execute_review(engine, submission, version, review)
        return self.get_detail(actor, submission.id)

    def _replay_submission(self, actor: Actor, submission_id: UUID) -> SubmissionDetail:
        detail = self.get_detail(actor, submission_id)
        if not detail.versions or not detail.versions[0].reviews:
            raise RuntimeError("Submission request has no original review.")
        original_review = detail.versions[0].reviews[0]
        if original_review.status in (ReviewStatus.PENDING, ReviewStatus.RUNNING):
            raise WorkflowError("review_in_progress", "The existing review is still running.", 409)
        if original_review.status == ReviewStatus.FAILED:
            if original_review.error_category is None:
                raise RuntimeError("Failed review has no error category.")
            raise ReviewFailedError(
                submission_id, original_review.id, original_review.error_category
            )
        return detail

    def list_submissions(self, actor: Actor) -> list[Submission]:
        with self.database.read() as repositories:
            submissions = repositories.submissions.list_all()
        if actor.role == ActorRole.MARKETING:
            return [submission for submission in submissions if submission.created_by == actor.id]
        _require_role(actor, ActorRole.COMPLIANCE)
        return [
            submission
            for submission in submissions
            if submission.status != SubmissionStatus.SUBMITTED
        ]

    def get_detail(self, actor: Actor, submission_id: UUID) -> SubmissionDetail:
        with self.database.read() as repositories:
            submission = _submission(repositories, submission_id, actor)
            thresholds: dict[str, float] = {}
            for event in repositories.audit.list_for_submission(submission.id):
                review_id = event.metadata.get("review_run_id")
                threshold = event.metadata.get("low_confidence_threshold")
                if (
                    event.action == "review.started"
                    and isinstance(review_id, str)
                    and isinstance(threshold, (int, float))
                    and not isinstance(threshold, bool)
                    and 0 <= threshold <= 1
                ):
                    thresholds[review_id] = float(threshold)
            versions: list[VersionDetail] = []
            for version in repositories.submissions.list_versions(submission.id):
                reviews = []
                for review in repositories.reviews.list_for_version(version.id):
                    threshold = thresholds.get(str(review.id), self.low_confidence_threshold)
                    findings = [
                        FindingDetail(
                            finding=finding,
                            requires_human_judgment=finding.confidence < threshold,
                            responses=repositories.marketing_responses.list_for_finding(finding.id),
                            feedback=repositories.compliance.list_feedback(finding.id),
                        )
                        for finding in repositories.reviews.list_findings(review.id)
                    ]
                    reviews.append(
                        ReviewDetail(**review.model_dump(exclude={"raw_output"}), findings=findings)
                    )
                versions.append(
                    VersionDetail(
                        version=version,
                        reviews=reviews,
                        decisions=repositories.compliance.list_decisions(version.id),
                    )
                )
            return SubmissionDetail(submission=submission, versions=versions)

    def compare_versions(
        self, actor: Actor, submission_id: UUID, from_version: int, to_version: int
    ) -> VersionComparison:
        with self.database.read() as repositories:
            submission = _submission(repositories, submission_id, actor)
            versions = {
                v.version_number: v for v in repositories.submissions.list_versions(submission.id)
            }
        if from_version not in versions or to_version not in versions:
            raise WorkflowError("not_found", "Version not found.", 404)
        diff_lines = difflib.unified_diff(
            versions[from_version].content.splitlines(keepends=True),
            versions[to_version].content.splitlines(keepends=True),
            fromfile=f"version-{from_version}",
            tofile=f"version-{to_version}",
        )
        diff = "".join(line if line.endswith(("\n", "\r")) else line + "\n" for line in diff_lines)
        return VersionComparison(
            from_version=from_version, to_version=to_version, unified_diff=diff
        )

    def retry_review(
        self, actor: Actor, submission_id: UUID, expected_version: int, expected_revision: int
    ) -> SubmissionDetail:
        _require_role(actor, ActorRole.MARKETING)
        engine = self._engine()
        with self.database.transaction() as repositories:
            submission = _submission(repositories, submission_id, actor)
            _check_expected(submission, expected_version, expected_revision)
            _require_status(submission, SubmissionStatus.SUBMITTED)
            version = _current_version(repositories, submission)
            previous = _latest_review(repositories, version)
            if previous is None or previous.status != ReviewStatus.FAILED:
                raise WorkflowError(
                    "invalid_transition", "Only a failed review can be retried.", 409
                )
            review = self._start_review(
                repositories, submission, version, submission.revision, engine
            )
        self._execute_review(engine, submission, version, review)
        return self.get_detail(actor, submission_id)

    def revise(
        self,
        actor: Actor,
        submission_id: UUID,
        expected_version: int,
        expected_revision: int,
        content: str,
        fixed_finding_ids: list[UUID],
    ) -> SubmissionDetail:
        _require_role(actor, ActorRole.MARKETING)
        engine = self._engine()
        with self.database.transaction() as repositories:
            submission = _submission(repositories, submission_id, actor)
            _check_expected(submission, expected_version, expected_revision)
            _require_status(submission, SubmissionStatus.AI_REVIEWED, SubmissionStatus.RETURNED)
            parent = _current_version(repositories, submission)
            if content == parent.content:
                raise WorkflowError(
                    "invalid_input", "Revised content must differ from the current version.", 422
                )
            try:
                normalize_advertisement(
                    content,
                    title=submission.title,
                    channel=submission.channel.value,
                    product_type=submission.product_type.value,
                )
            except AdvertisementInputError as error:
                raise WorkflowError("invalid_input", str(error), 422) from error
            if len(set(fixed_finding_ids)) != len(fixed_finding_ids):
                raise WorkflowError("invalid_input", "Fixed findings must be unique.", 422)
            for finding_id in fixed_finding_ids:
                origin, _, _, finding = _finding_origin(repositories, finding_id, actor)
                responses = repositories.marketing_responses.list_for_finding(finding.id)
                if (
                    origin.id != submission.id
                    or not responses
                    or responses[-1].disposition != MarketingDisposition.ACCEPTED
                ):
                    raise WorkflowError(
                        "invalid_transition", "Only accepted findings can be marked fixed.", 409
                    )
            version = SubmissionVersion(
                submission_id=submission.id,
                version_number=parent.version_number + 1,
                parent_version_id=parent.id,
                content=content,
                content_hash=sha256(content.encode("utf-8")).hexdigest(),
                created_by=actor.id,
            )
            revision = repositories.submissions.add_version(version, actor, submission.revision)
            revision = repositories.submissions.update_status(
                submission.id, version.id, SubmissionStatus.SUBMITTED, actor, revision
            )
            for finding_id in fixed_finding_ids:
                response = MarketingResponse(
                    finding_id=finding_id,
                    disposition=MarketingDisposition.ACCEPTED,
                    fixed_version_id=version.id,
                    actor_id=actor.id,
                )
                revision = repositories.marketing_responses.add(
                    submission.id, response, actor, revision
                )
            review = self._start_review(repositories, submission, version, revision, engine)
        self._execute_review(engine, submission, version, review)
        return self.get_detail(actor, submission_id)

    def respond_to_finding(
        self,
        actor: Actor,
        finding_id: UUID,
        expected_version: int,
        expected_revision: int,
        disposition: MarketingDisposition,
        reason: str | None,
    ) -> SubmissionDetail:
        _require_role(actor, ActorRole.MARKETING)
        if disposition == MarketingDisposition.DISPUTED and (reason is None or not reason.strip()):
            raise WorkflowError("invalid_input", "A dispute requires a meaningful reason.", 422)
        with self.database.transaction() as repositories:
            submission, version, review, finding = _finding_origin(repositories, finding_id, actor)
            _check_expected(submission, expected_version, expected_revision)
            _require_status(submission, SubmissionStatus.AI_REVIEWED)
            current = _current_version(repositories, submission)
            current_review = _current_successful_review(repositories, current)
            responses = repositories.marketing_responses.list_for_finding(finding.id)
            historical_unanswered_high = (
                version.version_number < current.version_number
                and finding.severity == FindingSeverity.HIGH
                and not responses
                and review.status == ReviewStatus.SUCCEEDED
                and _latest_review(repositories, version) == review
            )
            if not (
                (version.id == current.id and current_review.id == review.id)
                or historical_unanswered_high
            ):
                raise WorkflowError(
                    "invalid_transition", "This finding cannot be responded to now.", 409
                )
            if (
                responses
                and responses[-1].disposition == disposition
                and responses[-1].reason == reason
            ):
                raise WorkflowError(
                    "duplicate_request", "This response has already been recorded.", 409
                )
            response = MarketingResponse(
                finding_id=finding.id, disposition=disposition, reason=reason, actor_id=actor.id
            )
            repositories.marketing_responses.add(
                submission.id, response, actor, submission.revision
            )
        return self.get_detail(actor, submission.id)

    def send_to_compliance(
        self, actor: Actor, submission_id: UUID, expected_version: int, expected_revision: int
    ) -> SubmissionDetail:
        _require_role(actor, ActorRole.MARKETING)
        with self.database.transaction() as repositories:
            submission = _submission(repositories, submission_id, actor)
            _check_expected(submission, expected_version, expected_revision)
            _require_status(submission, SubmissionStatus.AI_REVIEWED)
            current = _current_version(repositories, submission)
            _current_successful_review(repositories, current)
            versions = repositories.submissions.list_versions(submission.id)
            by_id = {version.id: version for version in versions}
            for version in versions:
                review = _latest_review(repositories, version)
                if review is None or review.status != ReviewStatus.SUCCEEDED:
                    continue
                for finding in repositories.reviews.list_findings(review.id):
                    if finding.severity != FindingSeverity.HIGH:
                        continue
                    responses = repositories.marketing_responses.list_for_finding(finding.id)
                    response = responses[-1] if responses else None
                    if (
                        response is not None
                        and response.disposition == MarketingDisposition.DISPUTED
                    ):
                        continue
                    fixed = (
                        by_id.get(response.fixed_version_id)
                        if response is not None and response.fixed_version_id is not None
                        else None
                    )
                    fixed_review = _latest_review(repositories, fixed) if fixed else None
                    if (
                        response is None
                        or response.disposition != MarketingDisposition.ACCEPTED
                        or fixed is None
                        or fixed_review is None
                        or fixed_review.status != ReviewStatus.SUCCEEDED
                        or any(
                            f.issue_code == finding.issue_code
                            for f in repositories.reviews.list_findings(fixed_review.id)
                        )
                    ):
                        raise WorkflowError(
                            "unresolved_findings",
                            "High-severity findings must be disputed or accepted and fixed.",
                            409,
                        )
            repositories.submissions.update_status(
                submission.id,
                current.id,
                SubmissionStatus.PENDING_COMPLIANCE,
                actor,
                submission.revision,
            )
        return self.get_detail(actor, submission_id)

    def decide(
        self,
        actor: Actor,
        submission_id: UUID,
        expected_version: int,
        expected_revision: int,
        outcome: DecisionOutcome,
        comments: str | None,
    ) -> SubmissionDetail:
        _require_role(actor, ActorRole.COMPLIANCE)
        if outcome == DecisionOutcome.RETURN and (comments is None or not comments.strip()):
            raise WorkflowError("invalid_input", "A return requires meaningful comments.", 422)
        with self.database.transaction() as repositories:
            submission = _submission(repositories, submission_id, actor)
            _check_expected(submission, expected_version, expected_revision)
            _require_status(submission, SubmissionStatus.PENDING_COMPLIANCE)
            version = _current_version(repositories, submission)
            review = _current_successful_review(repositories, version)
            decision = ComplianceDecision(
                version_id=version.id,
                review_run_id=review.id,
                outcome=outcome,
                comments=comments,
                actor_id=actor.id,
            )
            revision = repositories.compliance.add_decision(
                submission.id, decision, actor, submission.revision
            )
            status = {
                DecisionOutcome.APPROVE: SubmissionStatus.APPROVED,
                DecisionOutcome.RETURN: SubmissionStatus.RETURNED,
                DecisionOutcome.REJECT: SubmissionStatus.REJECTED,
            }[outcome]
            repositories.submissions.update_status(
                submission.id, version.id, status, actor, revision
            )
        return self.get_detail(actor, submission_id)

    def feedback(
        self,
        actor: Actor,
        finding_id: UUID,
        expected_version: int,
        expected_revision: int,
        assessment: FeedbackAssessment,
        comment: str | None,
    ) -> SubmissionDetail:
        _require_role(actor, ActorRole.COMPLIANCE)
        with self.database.transaction() as repositories:
            submission, _, _, finding = _finding_origin(repositories, finding_id, actor)
            _check_expected(submission, expected_version, expected_revision)
            _require_status(
                submission,
                SubmissionStatus.PENDING_COMPLIANCE,
                SubmissionStatus.RETURNED,
                SubmissionStatus.APPROVED,
                SubmissionStatus.REJECTED,
            )
            current = _current_version(repositories, submission)
            feedback_history = repositories.compliance.list_feedback(finding.id)
            if (
                feedback_history
                and feedback_history[-1].assessment == assessment
                and feedback_history[-1].comment == comment
            ):
                raise WorkflowError(
                    "duplicate_request", "This feedback has already been recorded.", 409
                )
            feedback = ComplianceFeedback(
                finding_id=finding.id, assessment=assessment, comment=comment, actor_id=actor.id
            )
            repositories.compliance.add_feedback(
                submission.id, current.id, feedback, actor, submission.revision
            )
        return self.get_detail(actor, submission.id)

    def audit_history(self, actor: Actor, submission_id: UUID) -> list[AuditEvent]:
        with self.database.read() as repositories:
            submission = _submission(repositories, submission_id, actor)
            return repositories.audit.list_for_submission(submission.id)
