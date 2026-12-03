"""Persistence behavior against isolated SQLite databases."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.domain.models import (
    Actor,
    ActorRole,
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
from app.persistence.repositories import PersistenceConflictError, StaleWriteError


@pytest.fixture
def database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "test.sqlite3")
    database.initialize()
    return database


@pytest.fixture
def actors() -> tuple[Actor, Actor, Actor]:
    return (
        Actor(id="marketer", role=ActorRole.MARKETING),
        Actor(id="reviewer", role=ActorRole.COMPLIANCE),
        Actor(id="review-engine", role=ActorRole.SYSTEM),
    )


def new_submission() -> tuple[Submission, SubmissionVersion]:
    submission = Submission(
        title="Synthetic offer",
        channel=MarketingChannel.EMAIL,
        product_type=ProductType.DEPOSIT,
        created_by="marketer",
    )
    return submission, new_version(submission.id, 1, "Original content")


def new_version(
    submission_id: UUID, version_number: int, content: str, parent: SubmissionVersion | None = None
) -> SubmissionVersion:
    return SubmissionVersion(
        submission_id=submission_id,
        version_number=version_number,
        parent_version_id=parent.id if parent else None,
        content=content,
        content_hash=sha256(content.encode()).hexdigest(),
        created_by="marketer",
    )


def new_review(version: SubmissionVersion) -> ReviewRun:
    return ReviewRun(
        version_id=version.id,
        status=ReviewStatus.RUNNING,
        provider="test-provider",
        model_identifier="test-model",
        prompt_version="prompt-v1",
        regulatory_reference_version="reference-hash",
        taxonomy_version="taxonomy-v1",
    )


def new_finding(review: ReviewRun) -> ComplianceFinding:
    return ComplianceFinding(
        review_run_id=review.id,
        issue_code="FDIC_MISSING_STATEMENT",
        regulation="12 CFR Part 328, Subpart A",
        offending_text=None,
        explanation="A statement may be missing.",
        suggested_fix="Confirm and add the appropriate statement.",
        severity=FindingSeverity.HIGH,
        confidence=0.8,
    )


def successful_review() -> ReviewCompletion:
    return ReviewCompletion(
        status=ReviewStatus.SUCCEEDED, duration_ms=25, raw_output='{"findings":[]}'
    )


def test_full_history_and_audit_round_trip(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    marketer, compliance, system = actors
    submission, version = new_submission()
    review = new_review(version)
    finding = new_finding(review)
    response = MarketingResponse(
        finding_id=finding.id,
        disposition=MarketingDisposition.DISPUTED,
        reason="The statement appears in the supplied footer.",
        actor_id=marketer.id,
    )
    decision = ComplianceDecision(
        version_id=version.id,
        review_run_id=review.id,
        outcome=DecisionOutcome.APPROVE,
        actor_id=compliance.id,
    )
    feedback = ComplianceFeedback(
        finding_id=finding.id,
        assessment=FeedbackAssessment.INCORRECT,
        actor_id=compliance.id,
    )

    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, marketer)
        revision = repositories.reviews.start(submission.id, review, system, 0)
        revision = repositories.reviews.complete(
            submission.id, review.id, successful_review(), [finding], system, revision
        )
        revision = repositories.marketing_responses.add(submission.id, response, marketer, revision)
        revision = repositories.compliance.add_feedback(
            submission.id, version.id, feedback, compliance, revision
        )
        revision = repositories.compliance.add_decision(
            submission.id, decision, compliance, revision
        )
        repositories.submissions.update_status(
            submission.id, version.id, SubmissionStatus.APPROVED, compliance, revision
        )

    with database.read() as repositories:
        saved = repositories.submissions.get(submission.id)
        assert saved is not None
        assert saved.status == SubmissionStatus.APPROVED
        assert saved.revision == 6
        assert repositories.submissions.list_all() == [saved]
        assert repositories.submissions.get_version(version.id) == version
        assert repositories.submissions.list_versions(submission.id) == [version]
        saved_review = repositories.reviews.get(review.id)
        assert saved_review is not None
        assert saved_review.status == ReviewStatus.SUCCEEDED
        assert saved_review.model_identifier == "test-model"
        assert saved_review.prompt_version == "prompt-v1"
        assert saved_review.regulatory_reference_version == "reference-hash"
        assert repositories.reviews.list_findings(review.id) == [finding]
        assert repositories.marketing_responses.list_for_finding(finding.id) == [response]
        assert repositories.compliance.list_decisions(version.id) == [decision]
        assert repositories.compliance.list_feedback(finding.id) == [feedback]
        events = repositories.audit.list_for_submission(submission.id)
        assert [event.action for event in events] == [
            "submission.created",
            "review.started",
            "review.completed",
            "marketing.responded",
            "compliance.feedback_recorded",
            "compliance.decided",
            "submission.status_changed",
        ]
        assert events[1].actor_role == ActorRole.SYSTEM
        assert events[1].metadata["model_identifier"] == "test-model"
        assert all(
            event.submission_id == submission.id and event.version_id == version.id
            for event in events
        )
        assert all(event.created_at.utcoffset() == timedelta(0) for event in events)


def test_foreign_keys_are_enabled_on_each_connection_and_reject_orphans(database: Database) -> None:
    for _ in range(2):
        with closing(database._connect()) as connection:
            assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
                connection.execute(
                    """
                    INSERT INTO submission_versions
                        (id, submission_id, version_number, content, content_hash,
                         created_by, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (str(uuid4()), str(uuid4()), 1, "text", "hash", "actor", "time"),
                )


def test_unique_versions_and_history_preserved(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    marketer, _, system = actors
    submission, version = new_submission()
    review = new_review(version)
    finding = new_finding(review)
    revision = new_version(submission.id, 2, "Revised content", version)
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, marketer)
        current = repositories.reviews.start(submission.id, review, system, 0)
        current = repositories.reviews.complete(
            submission.id, review.id, successful_review(), [finding], system, current
        )
        repositories.submissions.add_version(revision, marketer, current)

    with closing(database._connect()) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="already exists"):
            connection.execute(
                """
                INSERT INTO submission_versions
                    (id, submission_id, version_number, content, content_hash,
                     created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid4()), str(submission.id), 1, "duplicate", "hash", "marketer", "time"),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE submission_versions SET content = ? WHERE id = ?",
                ("changed", str(version.id)),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute("DELETE FROM findings WHERE id = ?", (str(finding.id),))
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE review_runs SET raw_output = ? WHERE id = ?", ("{}", str(review.id))
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                """
                INSERT INTO findings
                    (id, review_run_id, issue_code, regulation, explanation, suggested_fix,
                     severity, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid4()), str(review.id), "X", "citation", "reason", "fix", "high", 0.5),
            )

    with database.read() as repositories:
        assert repositories.submissions.list_versions(submission.id) == [version, revision]
        assert repositories.reviews.list_for_version(version.id)[0].id == review.id
        assert repositories.reviews.list_findings(review.id) == [finding]


def test_transaction_rolls_back_mutation_and_audit(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    with pytest.raises(RuntimeError, match="abort"):
        with database.transaction() as repositories:
            repositories.submissions.create(submission, version, actors[0])
            raise RuntimeError("abort")
    with database.read() as repositories:
        assert repositories.submissions.get(submission.id) is None
        assert repositories.audit.list_for_submission(submission.id) == []


def test_failed_audit_rolls_back_write_even_if_caller_catches_error(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])
    with closing(database._connect()) as connection:
        connection.execute(
            """
            CREATE TRIGGER reject_revision_audit BEFORE INSERT ON audit_events
            WHEN NEW.action = 'submission.revised'
            BEGIN SELECT RAISE(ABORT, 'audit failure'); END
            """
        )
    revision = new_version(submission.id, 2, "Revision", version)
    with database.transaction() as repositories:
        with pytest.raises(sqlite3.IntegrityError, match="audit failure"):
            repositories.submissions.add_version(revision, actors[0], 0)
    with database.read() as repositories:
        saved = repositories.submissions.get(submission.id)
        assert saved is not None and saved.revision == 0 and saved.current_version_number == 1
        assert repositories.submissions.list_versions(submission.id) == [version]
        assert len(repositories.audit.list_for_submission(submission.id)) == 1


def test_audit_events_are_append_only_even_for_replace(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])
    with closing(database._connect()) as connection:
        for statement in (
            "UPDATE audit_events SET action = 'changed'",
            "DELETE FROM audit_events",
            "INSERT OR REPLACE INTO audit_events SELECT * FROM audit_events",
        ):
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                connection.execute(statement)
        connection.execute("PRAGMA recursive_triggers = OFF")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("INSERT OR REPLACE INTO audit_events SELECT * FROM audit_events")


def test_stale_writes_cannot_overwrite_versions_or_decisions(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    marketer, compliance, system = actors
    submission, version = new_submission()
    review = new_review(version)
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, marketer)
        revision = repositories.reviews.start(submission.id, review, system, 0)
        revision = repositories.reviews.complete(
            submission.id, review.id, successful_review(), [], system, revision
        )
    new_revision = new_version(submission.id, 2, "New content", version)
    with database.transaction() as repositories:
        repositories.submissions.add_version(new_revision, marketer, revision)
    stale_decision = ComplianceDecision(
        version_id=version.id,
        review_run_id=review.id,
        outcome=DecisionOutcome.APPROVE,
        actor_id=compliance.id,
    )
    with pytest.raises(StaleWriteError):
        with database.transaction() as repositories:
            repositories.compliance.add_decision(
                submission.id, stale_decision, compliance, revision
            )
    with pytest.raises(StaleWriteError):
        with database.transaction() as repositories:
            repositories.submissions.add_version(
                new_version(submission.id, 2, "Another version", version), marketer, revision
            )
    with database.read() as repositories:
        assert repositories.submissions.list_versions(submission.id) == [version, new_revision]
        assert repositories.compliance.list_decisions(version.id) == []
        assert len(repositories.audit.list_for_submission(submission.id)) == 4


def test_failed_review_is_distinct_from_clean_success(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    review = new_review(version)
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])
        revision = repositories.reviews.start(submission.id, review, actors[2], 0)
        revision = repositories.reviews.complete(
            submission.id,
            review.id,
            ReviewCompletion(status=ReviewStatus.FAILED, duration_ms=10, error_category="timeout"),
            [],
            actors[2],
            revision,
        )
        retry = new_review(version)
        revision = repositories.reviews.start(submission.id, retry, actors[2], revision)
        repositories.reviews.complete(
            submission.id, retry.id, successful_review(), [], actors[2], revision
        )
    with database.read() as repositories:
        runs = repositories.reviews.list_for_version(version.id)
        assert {run.status for run in runs} == {ReviewStatus.FAILED, ReviewStatus.SUCCEEDED}
        assert next(run for run in runs if run.id == review.id).error_category == "timeout"
        current = repositories.submissions.get(submission.id)
        assert current is not None
        assert current.status == SubmissionStatus.SUBMITTED and current.revision == 4
        assert repositories.reviews.list_findings(retry.id) == []


def test_review_attempts_follow_insertion_order_when_timestamps_collide(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    review = new_review(version).model_copy(
        update={"id": UUID("ffffffff-ffff-ffff-ffff-ffffffffffff"), "started_at": timestamp}
    )
    retry = new_review(version).model_copy(
        update={"id": UUID("00000000-0000-0000-0000-000000000001"), "started_at": timestamp}
    )
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])
        revision = repositories.reviews.start(submission.id, review, actors[2], 0)
        revision = repositories.reviews.complete(
            submission.id,
            review.id,
            ReviewCompletion(status=ReviewStatus.FAILED, duration_ms=1, error_category="timeout"),
            [],
            actors[2],
            revision,
        )
        revision = repositories.reviews.start(submission.id, retry, actors[2], revision)
        repositories.reviews.complete(
            submission.id, retry.id, successful_review(), [], actors[2], revision
        )
    with database.read() as repositories:
        assert [run.id for run in repositories.reviews.list_for_version(version.id)] == [
            review.id,
            retry.id,
        ]


def test_failed_review_rejects_findings_and_invalid_confidence(database: Database) -> None:
    submission, version = new_submission()
    review = new_review(version)
    finding = new_finding(review)
    with pytest.raises(ValidationError):
        ComplianceFinding(**{**finding.model_dump(), "confidence": 1.1})
    with pytest.raises(ValidationError):
        ReviewCompletion(status=ReviewStatus.SUCCEEDED, duration_ms=1)
    with pytest.raises(PersistenceConflictError, match="failed review"):
        with database.transaction() as repositories:
            repositories.reviews.complete(
                submission.id,
                review.id,
                ReviewCompletion(
                    status=ReviewStatus.FAILED, duration_ms=1, error_category="timeout"
                ),
                [finding],
                Actor(id="system", role=ActorRole.SYSTEM),
                0,
            )


def test_concurrent_revisions_accept_only_one_writer(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])

    start = Barrier(2)

    def revise(content: str) -> str:
        candidate = new_version(submission.id, 2, content, version)
        start.wait(timeout=5)
        try:
            with database.transaction() as repositories:
                repositories.submissions.add_version(candidate, actors[0], 0)
        except StaleWriteError:
            return "stale"
        return "saved"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(revise, ["Revision A", "Revision B"]))
    assert sorted(outcomes) == ["saved", "stale"]
    with database.read() as repositories:
        assert len(repositories.submissions.list_versions(submission.id)) == 2
        assert len(repositories.audit.list_for_submission(submission.id)) == 2


def test_partial_review_completion_rolls_back_even_when_error_is_caught(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    review = new_review(version)
    finding = new_finding(review)
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])
        revision = repositories.reviews.start(submission.id, review, actors[2], 0)
        with pytest.raises(sqlite3.IntegrityError):
            repositories.reviews.complete(
                submission.id,
                review.id,
                successful_review(),
                [finding, finding],
                actors[2],
                revision,
            )
    with database.read() as repositories:
        current = repositories.submissions.get(submission.id)
        saved_review = repositories.reviews.get(review.id)
        assert current is not None and current.revision == 1
        assert saved_review is not None and saved_review.status == ReviewStatus.RUNNING
        assert repositories.reviews.list_findings(review.id) == []
        assert len(repositories.audit.list_for_submission(submission.id)) == 2


def test_review_can_finish_for_a_historical_version_without_advancing_submission(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    review = new_review(version)
    revised = new_version(submission.id, 2, "Revised while reviewing", version)
    finding = new_finding(review)
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])
        review_revision = repositories.reviews.start(submission.id, review, actors[2], 0)
        current_revision = repositories.submissions.add_version(revised, actors[0], review_revision)

    with pytest.raises(StaleWriteError):
        with database.transaction() as repositories:
            repositories.reviews.complete(
                submission.id, review.id, successful_review(), [finding], actors[2], review_revision
            )
    with database.transaction() as repositories:
        repositories.reviews.complete(
            submission.id, review.id, successful_review(), [finding], actors[2], current_revision
        )
    with database.read() as repositories:
        current = repositories.submissions.get(submission.id)
        assert current is not None
        assert current.current_version_number == 2
        assert current.status == SubmissionStatus.SUBMITTED
        assert repositories.reviews.list_findings(review.id) == [finding]
        assert repositories.audit.list_for_submission(submission.id)[-1].version_id == version.id


def test_read_context_cannot_write(database: Database, actors: tuple[Actor, Actor, Actor]) -> None:
    submission, version = new_submission()
    with database.read() as repositories, pytest.raises(RuntimeError, match="transaction"):
        repositories.submissions.create(submission, version, actors[0])


def test_accepted_response_can_reference_a_later_version(
    database: Database, actors: tuple[Actor, Actor, Actor]
) -> None:
    submission, version = new_submission()
    review = new_review(version)
    finding = new_finding(review)
    revised = new_version(submission.id, 2, "Revised content", version)
    with database.transaction() as repositories:
        repositories.submissions.create(submission, version, actors[0])
        revision = repositories.reviews.start(submission.id, review, actors[2], 0)
        revision = repositories.reviews.complete(
            submission.id, review.id, successful_review(), [finding], actors[2], revision
        )
        revision = repositories.submissions.add_version(revised, actors[0], revision)
        response = MarketingResponse(
            finding_id=finding.id,
            disposition=MarketingDisposition.ACCEPTED,
            fixed_version_id=revised.id,
            actor_id=actors[0].id,
        )
        repositories.marketing_responses.add(submission.id, response, actors[0], revision)
    with database.read() as repositories:
        assert repositories.marketing_responses.list_for_finding(finding.id) == [response]
        assert repositories.audit.list_for_submission(submission.id)[-1].version_id == revised.id


def test_timestamps_are_normalized_to_utc() -> None:
    submission, version = new_submission()
    local_time = datetime(2026, 1, 1, 12, 0, tzinfo=timezone(timedelta(hours=5)))
    converted = Submission.model_validate({**submission.model_dump(), "created_at": local_time})
    assert converted.created_at == datetime(2026, 1, 1, 7, 0, tzinfo=UTC)
    with pytest.raises(ValidationError):
        SubmissionVersion.model_validate(
            {**version.model_dump(), "created_at": datetime(2026, 1, 1)}
        )
