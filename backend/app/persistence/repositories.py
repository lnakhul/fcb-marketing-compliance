"""Domain-specific SQLite repositories for versioned submission history.

Write methods require an explicit Database.transaction() and append their audit
event in the same transaction. Workflow authorization belongs to a later layer.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from pydantic import BaseModel, JsonValue

from app.domain.models import (
    Actor,
    AuditEvent,
    ComplianceDecision,
    ComplianceFeedback,
    ComplianceFinding,
    MarketingDisposition,
    MarketingResponse,
    ReviewCompletion,
    ReviewRun,
    ReviewStatus,
    Submission,
    SubmissionStatus,
    SubmissionVersion,
    utc_now,
)


class StaleWriteError(Exception):
    """A submission revision or current version no longer matches."""


class PersistenceConflictError(Exception):
    """Related records cannot be combined as requested."""


def _record[Record: BaseModel](record_type: type[Record], row: sqlite3.Row) -> Record:
    return record_type.model_validate(dict(row))


class _Store:
    def __init__(self, connection: sqlite3.Connection, writable: bool) -> None:
        self.connection = connection
        self.writable = writable

    @contextmanager
    def write(self) -> Iterator[None]:
        if not self.writable:
            raise RuntimeError("Writes require an explicit transaction.")
        self.connection.execute("SAVEPOINT repository_write")
        try:
            yield
            self.connection.execute("RELEASE SAVEPOINT repository_write")
        except BaseException:
            self.connection.execute("ROLLBACK TO SAVEPOINT repository_write")
            self.connection.execute("RELEASE SAVEPOINT repository_write")
            raise

    def bump_revision(
        self,
        submission_id: UUID,
        version_id: UUID,
        expected_revision: int,
        *,
        require_current: bool = True,
    ) -> int:
        result = self.connection.execute(
            """
            UPDATE submissions SET revision = revision + 1, updated_at = ?
            WHERE id = ? AND revision = ?
              AND EXISTS (
                  SELECT 1 FROM submission_versions
                  WHERE id = ? AND submission_id = submissions.id
                    AND (? = 0 OR version_number = submissions.current_version_number)
              )
            """,
            (
                utc_now().isoformat(),
                str(submission_id),
                expected_revision,
                str(version_id),
                require_current,
            ),
        )
        if result.rowcount != 1:
            raise StaleWriteError("The submission revision or current version has changed.")
        return expected_revision + 1

    def audit(
        self,
        actor: Actor,
        action: str,
        submission_id: UUID,
        version_id: UUID,
        metadata: dict[str, JsonValue],
    ) -> None:
        event = AuditEvent(
            actor_id=actor.id,
            actor_role=actor.role,
            action=action,
            submission_id=submission_id,
            version_id=version_id,
            metadata=metadata,
        )
        values = event.model_dump(mode="json")
        values["metadata"] = json.dumps(event.metadata, sort_keys=True)
        self.connection.execute(
            """
            INSERT INTO audit_events
                (id, actor_id, actor_role, action, submission_id, version_id, created_at, metadata)
            VALUES
                (:id, :actor_id, :actor_role, :action, :submission_id, :version_id,
                 :created_at, :metadata)
            """,
            values,
        )

    def finding_submission(self, finding_id: UUID) -> sqlite3.Row:
        row: sqlite3.Row | None = self.connection.execute(
            """
            SELECT v.id AS version_id, v.version_number, v.submission_id, r.id AS review_run_id
            FROM findings AS f
            JOIN review_runs AS r ON r.id = f.review_run_id
            JOIN submission_versions AS v ON v.id = r.version_id
            WHERE f.id = ?
            """,
            (str(finding_id),),
        ).fetchone()
        if row is None:
            raise PersistenceConflictError("Finding does not exist.")
        return row


class SubmissionRepository:
    """Persist submissions and immutable versions without making workflow decisions."""

    def __init__(self, store: _Store) -> None:
        self._store = store

    def create(self, submission: Submission, version: SubmissionVersion, actor: Actor) -> None:
        if (
            version.submission_id != submission.id
            or version.version_number != 1
            or version.parent_version_id is not None
            or submission.current_version_number != 1
            or submission.revision != 0
            or submission.created_by != actor.id
            or version.created_by != actor.id
        ):
            raise PersistenceConflictError("Initial submission, version, or actor does not match.")
        with self._store.write():
            self._store.connection.execute(
                """
                INSERT INTO submissions
                    (id, title, channel, product_type, status, current_version_number,
                     revision, created_by, created_at, updated_at)
                VALUES
                    (:id, :title, :channel, :product_type, :status, :current_version_number,
                     :revision, :created_by, :created_at, :updated_at)
                """,
                submission.model_dump(mode="json"),
            )
            self._insert_version(version)
            self._store.audit(actor, "submission.created", submission.id, version.id, {})

    def get_request(self, actor_id: str, request_key: str) -> tuple[UUID, str] | None:
        row = self._store.connection.execute(
            "SELECT submission_id, request_hash FROM submission_requests "
            "WHERE actor_id = ? AND request_key = ?",
            (actor_id, request_key),
        ).fetchone()
        return (UUID(row["submission_id"]), row["request_hash"]) if row else None

    def record_request(
        self, actor_id: str, request_key: str, request_hash: str, submission_id: UUID
    ) -> None:
        with self._store.write():
            self._store.connection.execute(
                "INSERT INTO submission_requests "
                "(actor_id, request_key, request_hash, submission_id) "
                "VALUES (?, ?, ?, ?)",
                (actor_id, request_key, request_hash, str(submission_id)),
            )

    def _insert_version(self, version: SubmissionVersion) -> None:
        self._store.connection.execute(
            """
            INSERT INTO submission_versions
                (id, submission_id, version_number, parent_version_id, content,
                 content_hash, created_by, created_at)
            VALUES
                (:id, :submission_id, :version_number, :parent_version_id, :content,
                 :content_hash, :created_by, :created_at)
            """,
            version.model_dump(mode="json"),
        )

    def add_version(self, version: SubmissionVersion, actor: Actor, expected_revision: int) -> int:
        if version.parent_version_id is None or version.created_by != actor.id:
            raise PersistenceConflictError("A revision requires its parent version and actor.")
        with self._store.write():
            revision = self._store.bump_revision(
                version.submission_id, version.parent_version_id, expected_revision
            )
            parent = self._store.connection.execute(
                "SELECT version_number FROM submission_versions WHERE id = ? AND submission_id = ?",
                (str(version.parent_version_id), str(version.submission_id)),
            ).fetchone()
            if parent is None or version.version_number != parent["version_number"] + 1:
                raise PersistenceConflictError("Version number must follow its parent.")
            self._insert_version(version)
            self._store.connection.execute(
                "UPDATE submissions SET current_version_number = ? WHERE id = ?",
                (version.version_number, str(version.submission_id)),
            )
            self._store.audit(actor, "submission.revised", version.submission_id, version.id, {})
            return revision

    def update_status(
        self,
        submission_id: UUID,
        version_id: UUID,
        status: SubmissionStatus,
        actor: Actor,
        expected_revision: int,
    ) -> int:
        """Persist a caller-authorized status; transition policy belongs to the service layer."""
        with self._store.write():
            revision = self._store.bump_revision(submission_id, version_id, expected_revision)
            self._store.connection.execute(
                "UPDATE submissions SET status = ? WHERE id = ?", (status.value, str(submission_id))
            )
            self._store.audit(
                actor, "submission.status_changed", submission_id, version_id, {"status": status}
            )
            return revision

    def get(self, submission_id: UUID) -> Submission | None:
        row = self._store.connection.execute(
            "SELECT * FROM submissions WHERE id = ?", (str(submission_id),)
        ).fetchone()
        return _record(Submission, row) if row is not None else None

    def list_all(self) -> list[Submission]:
        """List submissions; the caller must apply its authorization policy."""
        rows = self._store.connection.execute("SELECT * FROM submissions ORDER BY created_at, id")
        return [_record(Submission, row) for row in rows]

    def get_version(self, version_id: UUID) -> SubmissionVersion | None:
        row = self._store.connection.execute(
            "SELECT * FROM submission_versions WHERE id = ?", (str(version_id),)
        ).fetchone()
        return _record(SubmissionVersion, row) if row is not None else None

    def list_versions(self, submission_id: UUID) -> list[SubmissionVersion]:
        rows = self._store.connection.execute(
            "SELECT * FROM submission_versions WHERE submission_id = ? ORDER BY version_number",
            (str(submission_id),),
        )
        return [_record(SubmissionVersion, row) for row in rows]


class ReviewRepository:
    """Persist individual review executions and their immutable findings."""

    def __init__(self, store: _Store) -> None:
        self._store = store

    def start(
        self,
        submission_id: UUID,
        review: ReviewRun,
        actor: Actor,
        expected_revision: int,
        *,
        execution_metadata: dict[str, JsonValue] | None = None,
    ) -> int:
        if (
            review.status not in (ReviewStatus.PENDING, ReviewStatus.RUNNING)
            or review.completed_at is not None
            or review.duration_ms is not None
            or review.raw_output is not None
            or review.error_category is not None
        ):
            raise PersistenceConflictError("A new review must be pending or running.")
        with self._store.write():
            revision = self._store.bump_revision(
                submission_id, review.version_id, expected_revision
            )
            self._store.connection.execute(
                """
                INSERT INTO review_runs
                    (id, version_id, status, provider, model_identifier, prompt_version,
                     regulatory_reference_version, taxonomy_version, started_at, completed_at,
                     duration_ms, input_tokens, output_tokens, raw_output, error_category)
                VALUES
                    (:id, :version_id, :status, :provider, :model_identifier, :prompt_version,
                     :regulatory_reference_version, :taxonomy_version, :started_at, :completed_at,
                     :duration_ms, :input_tokens, :output_tokens, :raw_output, :error_category)
                """,
                review.model_dump(mode="json"),
            )
            self._store.audit(
                actor,
                "review.started",
                submission_id,
                review.version_id,
                {
                    "review_run_id": str(review.id),
                    "provider": review.provider,
                    "model_identifier": review.model_identifier,
                    "prompt_version": review.prompt_version,
                    "regulatory_reference_version": review.regulatory_reference_version,
                    "taxonomy_version": review.taxonomy_version,
                    **(execution_metadata or {}),
                },
            )
            return revision

    def complete(
        self,
        submission_id: UUID,
        review_id: UUID,
        completion: ReviewCompletion,
        findings: list[ComplianceFinding],
        actor: Actor,
        expected_revision: int,
    ) -> int:
        if completion.status == ReviewStatus.FAILED and findings:
            raise PersistenceConflictError("A failed review cannot have validated findings.")
        if any(finding.review_run_id != review_id for finding in findings):
            raise PersistenceConflictError("Every finding must reference this review.")
        with self._store.write():
            review = self.get(review_id)
            if review is None or review.status not in (ReviewStatus.PENDING, ReviewStatus.RUNNING):
                raise PersistenceConflictError("Review does not exist or is already complete.")
            if completion.completed_at < review.started_at:
                raise PersistenceConflictError("Review completion precedes its start.")
            revision = self._store.bump_revision(
                submission_id, review.version_id, expected_revision, require_current=False
            )
            for finding in findings:
                self._store.connection.execute(
                    """
                    INSERT INTO findings
                        (id, review_run_id, issue_code, regulation, offending_text, explanation,
                         suggested_fix, severity, confidence)
                    VALUES
                        (:id, :review_run_id, :issue_code, :regulation, :offending_text,
                         :explanation, :suggested_fix, :severity, :confidence)
                    """,
                    finding.model_dump(mode="json"),
                )
            values = completion.model_dump(mode="json")
            values["id"] = str(review_id)
            self._store.connection.execute(
                """
                UPDATE review_runs SET status = :status, completed_at = :completed_at,
                    duration_ms = :duration_ms, input_tokens = :input_tokens,
                    output_tokens = :output_tokens, raw_output = :raw_output,
                    error_category = :error_category
                WHERE id = :id
                """,
                values,
            )
            action = (
                "review.completed"
                if completion.status == ReviewStatus.SUCCEEDED
                else "review.failed"
            )
            self._store.audit(
                actor,
                action,
                submission_id,
                review.version_id,
                {
                    "review_run_id": str(review_id),
                    "status": completion.status,
                    "duration_ms": completion.duration_ms,
                    "input_tokens": completion.input_tokens,
                    "output_tokens": completion.output_tokens,
                    "error_category": completion.error_category,
                },
            )
            return revision

    def get(self, review_id: UUID) -> ReviewRun | None:
        row = self._store.connection.execute(
            "SELECT * FROM review_runs WHERE id = ?", (str(review_id),)
        ).fetchone()
        return _record(ReviewRun, row) if row is not None else None

    def list_for_version(self, version_id: UUID) -> list[ReviewRun]:
        rows = self._store.connection.execute(
            "SELECT * FROM review_runs WHERE version_id = ? ORDER BY rowid",
            (str(version_id),),
        )
        return [_record(ReviewRun, row) for row in rows]

    def list_findings(self, review_id: UUID) -> list[ComplianceFinding]:
        rows = self._store.connection.execute(
            "SELECT * FROM findings WHERE review_run_id = ? ORDER BY rowid", (str(review_id),)
        )
        return [_record(ComplianceFinding, row) for row in rows]

    def get_finding(self, finding_id: UUID) -> ComplianceFinding | None:
        row = self._store.connection.execute(
            "SELECT * FROM findings WHERE id = ?", (str(finding_id),)
        ).fetchone()
        return _record(ComplianceFinding, row) if row is not None else None


class MarketingResponseRepository:
    """Persist Marketing responses without treating acceptance as correction."""

    def __init__(self, store: _Store) -> None:
        self._store = store

    def add(
        self, submission_id: UUID, response: MarketingResponse, actor: Actor, expected_revision: int
    ) -> int:
        if response.actor_id != actor.id:
            raise PersistenceConflictError("Response actor does not match.")
        with self._store.write():
            origin = self._store.finding_submission(response.finding_id)
            if origin["submission_id"] != str(submission_id):
                raise PersistenceConflictError("Finding belongs to a different submission.")
            version_id = UUID(origin["version_id"])
            if response.fixed_version_id is not None:
                fixed_version = self._store.connection.execute(
                    "SELECT submission_id, version_number FROM submission_versions WHERE id = ?",
                    (str(response.fixed_version_id),),
                ).fetchone()
                if (
                    response.disposition != MarketingDisposition.ACCEPTED
                    or fixed_version is None
                    or fixed_version["submission_id"] != str(submission_id)
                    or fixed_version["version_number"] <= origin["version_number"]
                ):
                    raise PersistenceConflictError("Fixed version must be a later revision.")
                version_id = response.fixed_version_id
            revision = self._store.bump_revision(
                submission_id,
                version_id,
                expected_revision,
                require_current=response.fixed_version_id is not None,
            )
            self._store.connection.execute(
                """
                INSERT INTO marketing_responses
                    (id, finding_id, disposition, reason, fixed_version_id, actor_id, created_at)
                VALUES
                    (:id, :finding_id, :disposition, :reason, :fixed_version_id, :actor_id,
                     :created_at)
                """,
                response.model_dump(mode="json"),
            )
            self._store.audit(
                actor,
                "marketing.responded",
                submission_id,
                version_id,
                {"response_id": str(response.id), "finding_id": str(response.finding_id)},
            )
            return revision

    def list_for_finding(self, finding_id: UUID) -> list[MarketingResponse]:
        rows = self._store.connection.execute(
            "SELECT * FROM marketing_responses WHERE finding_id = ? ORDER BY rowid",
            (str(finding_id),),
        )
        return [_record(MarketingResponse, row) for row in rows]


class ComplianceRepository:
    """Persist Compliance decisions and feedback without authorizing them."""

    def __init__(self, store: _Store) -> None:
        self._store = store

    def add_decision(
        self,
        submission_id: UUID,
        decision: ComplianceDecision,
        actor: Actor,
        expected_revision: int,
    ) -> int:
        if decision.actor_id != actor.id:
            raise PersistenceConflictError("Decision actor does not match.")
        with self._store.write():
            revision = self._store.bump_revision(
                submission_id, decision.version_id, expected_revision
            )
            self._store.connection.execute(
                """
                INSERT INTO compliance_decisions
                    (id, version_id, review_run_id, outcome, comments, actor_id, created_at)
                VALUES
                    (:id, :version_id, :review_run_id, :outcome, :comments, :actor_id, :created_at)
                """,
                decision.model_dump(mode="json"),
            )
            self._store.audit(
                actor,
                "compliance.decided",
                submission_id,
                decision.version_id,
                {"decision_id": str(decision.id), "outcome": decision.outcome},
            )
            return revision

    def add_feedback(
        self,
        submission_id: UUID,
        current_version_id: UUID,
        feedback: ComplianceFeedback,
        actor: Actor,
        expected_revision: int,
    ) -> int:
        if feedback.actor_id != actor.id:
            raise PersistenceConflictError("Feedback actor does not match.")
        with self._store.write():
            origin = self._store.finding_submission(feedback.finding_id)
            if origin["submission_id"] != str(submission_id):
                raise PersistenceConflictError("Finding belongs to a different submission.")
            revision = self._store.bump_revision(
                submission_id, current_version_id, expected_revision
            )
            self._store.connection.execute(
                """
                INSERT INTO compliance_feedback
                    (id, finding_id, assessment, comment, actor_id, created_at)
                VALUES
                    (:id, :finding_id, :assessment, :comment, :actor_id, :created_at)
                """,
                feedback.model_dump(mode="json"),
            )
            self._store.audit(
                actor,
                "compliance.feedback_recorded",
                submission_id,
                UUID(origin["version_id"]),
                {
                    "feedback_id": str(feedback.id),
                    "finding_id": str(feedback.finding_id),
                    "review_run_id": origin["review_run_id"],
                    "current_version_id": str(current_version_id),
                },
            )
            return revision

    def list_decisions(self, version_id: UUID) -> list[ComplianceDecision]:
        rows = self._store.connection.execute(
            "SELECT * FROM compliance_decisions WHERE version_id = ? ORDER BY rowid",
            (str(version_id),),
        )
        return [_record(ComplianceDecision, row) for row in rows]

    def list_feedback(self, finding_id: UUID) -> list[ComplianceFeedback]:
        rows = self._store.connection.execute(
            "SELECT * FROM compliance_feedback WHERE finding_id = ? ORDER BY rowid",
            (str(finding_id),),
        )
        return [_record(ComplianceFeedback, row) for row in rows]


class AuditRepository:
    """Read append-only audit events."""

    def __init__(self, store: _Store) -> None:
        self._store = store

    def list_for_submission(self, submission_id: UUID) -> list[AuditEvent]:
        rows = self._store.connection.execute(
            "SELECT * FROM audit_events WHERE submission_id = ? ORDER BY rowid",
            (str(submission_id),),
        )
        events = []
        for row in rows:
            values = dict(row)
            values["metadata"] = json.loads(values["metadata"])
            events.append(AuditEvent.model_validate(values))
        return events


class Repositories:
    """Repositories bound to one database transaction or read connection."""

    def __init__(self, connection: sqlite3.Connection, *, writable: bool) -> None:
        store = _Store(connection, writable)
        self.submissions = SubmissionRepository(store)
        self.reviews = ReviewRepository(store)
        self.marketing_responses = MarketingResponseRepository(store)
        self.compliance = ComplianceRepository(store)
        self.audit = AuditRepository(store)
