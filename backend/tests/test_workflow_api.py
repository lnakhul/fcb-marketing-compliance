"""End-to-end workflow and concurrency tests using isolated SQLite storage."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.api.dependencies import get_workflow_service
from app.config import Settings
from app.domain.models import Actor, ActorRole, MarketingDisposition, MarketingResponse
from app.main import create_app
from app.persistence.database import Database
from app.regulations.knowledge import load_regulatory_knowledge
from app.review.contracts import ReviewErrorCategory
from app.review.engine import ComplianceReviewEngine
from app.review.provider import FakeReviewProvider, ProviderError, ProviderRequest, ProviderResponse
from app.services.workflow import WorkflowService

REGULATIONS = Path(__file__).resolve().parents[2] / "regulations"
MARKETING = {"X-Demo-User": "marketing"}
COMPLIANCE = {"X-Demo-User": "compliance"}
CLEAN = ProviderResponse('{"findings":[]}')
HIGH = ProviderResponse(
    json.dumps(
        {
            "findings": [
                {
                    "issue_code": "FDIC_MISSING_STATEMENT",
                    "regulation": "12 CFR Part 328, Subpart A",
                    "offending_text": None,
                    "explanation": "The FDIC statement may be missing.",
                    "suggested_fix": "Confirm and add the FDIC statement.",
                    "severity": "high",
                    "confidence": 0.6,
                }
            ]
        }
    )
)


@pytest.fixture
def setup(tmp_path: Path) -> tuple[TestClient, FakeReviewProvider, Database]:
    database = Database(tmp_path / "workflow.sqlite3")
    database.initialize()
    provider = FakeReviewProvider(HIGH)
    engine = ComplianceReviewEngine(load_regulatory_knowledge(REGULATIONS), provider)
    service = WorkflowService(database, lambda: engine)
    app = create_app(Settings(database_path=tmp_path / "unused.sqlite3"))
    app.dependency_overrides[get_workflow_service] = lambda: service
    return TestClient(app), provider, database


def create(client: TestClient) -> dict[str, Any]:
    response = client.post(
        "/api/submissions",
        headers=MARKETING,
        json={
            "title": "Synthetic checking offer",
            "channel": "web",
            "product_type": "deposit",
            "content": "Open a checking account today.",
        },
    )
    assert response.status_code == 201, response.text
    detail = response.json()
    assert isinstance(detail, dict)
    return detail


def expected(detail: dict[str, Any]) -> dict[str, int]:
    submission = detail["submission"]
    assert isinstance(submission, dict)
    return {
        "expected_version": submission["current_version_number"],
        "expected_revision": submission["revision"],
    }


def submission_id(detail: dict[str, Any]) -> str:
    submission = detail["submission"]
    assert isinstance(submission, dict)
    value = submission["id"]
    assert isinstance(value, str)
    return value


def finding_id(detail: dict[str, Any], version: int = -1) -> str:
    versions = detail["versions"]
    assert isinstance(versions, list)
    value = versions[version]["reviews"][-1]["findings"][0]["finding"]["id"]
    assert isinstance(value, str)
    return value


def send(client: TestClient, detail: dict[str, Any]) -> Response:
    return client.post(
        f"/api/submissions/{submission_id(detail)}/submit-to-compliance",
        headers=MARKETING,
        json=expected(detail),
    )


def test_submission_accept_fix_feedback_and_approval(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    with client:
        detail = create(client)
        sid = submission_id(detail)
        fid = finding_id(detail)
        assert detail["submission"]["status"] == "AI_REVIEWED"
        assert detail["versions"][0]["reviews"][0]["findings"][0]["requires_human_judgment"]
        blocked = send(client, detail)
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "unresolved_findings"

        accepted = client.post(
            f"/api/findings/{fid}/responses",
            headers=MARKETING,
            json={**expected(detail), "disposition": "accepted"},
        )
        assert accepted.status_code == 201
        detail = accepted.json()
        assert send(client, detail).status_code == 409
        duplicate = client.post(
            f"/api/findings/{fid}/responses",
            headers=MARKETING,
            json={**expected(detail), "disposition": "accepted"},
        )
        assert duplicate.status_code == 409

        provider.response = CLEAN
        revised = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={
                **expected(detail),
                "content": "Open a checking account today. Member FDIC.",
                "fixed_finding_ids": [fid],
            },
        )
        assert revised.status_code == 201, revised.text
        detail = revised.json()
        assert detail["submission"]["status"] == "AI_REVIEWED"
        assert len(detail["versions"]) == 2
        assert (
            detail["versions"][0]["reviews"][0]["findings"][0]["responses"][-1]["fixed_version_id"]
            == detail["versions"][1]["version"]["id"]
        )
        diff = client.get(
            f"/api/submissions/{sid}/versions/compare?from_version=1&to_version=2",
            headers=MARKETING,
        )
        assert diff.status_code == 200 and "Member FDIC" in diff.json()["unified_diff"]
        pending = send(client, detail)
        assert pending.status_code == 200, pending.text
        detail = pending.json()
        denied = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=MARKETING,
            json={**expected(detail), "decision": "approve"},
        )
        assert denied.status_code == 403
        feedback = client.post(
            f"/api/findings/{fid}/feedback",
            headers=COMPLIANCE,
            json={**expected(detail), "assessment": "correct"},
        )
        assert feedback.status_code == 201, feedback.text
        detail = feedback.json()
        assert (
            detail["versions"][0]["reviews"][0]["findings"][0]["feedback"][0]["assessment"]
            == "correct"
        )
        approved = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=COMPLIANCE,
            json={**expected(detail), "decision": "approve"},
        )
        assert approved.status_code == 200
        detail = approved.json()
        assert detail["submission"]["status"] == "APPROVED"
        assert (
            client.post(
                f"/api/submissions/{sid}/versions",
                headers=MARKETING,
                json={**expected(detail), "content": "Another revision"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"/api/submissions/{sid}/decisions",
                headers=COMPLIANCE,
                json={**expected(detail), "decision": "reject"},
            ).status_code
            == 409
        )
        audit = client.get(f"/api/submissions/{sid}/audit", headers=COMPLIANCE)
        actions = [event["action"] for event in audit.json()]
        assert "submission.created" in actions
        assert actions.count("review.completed") == 2
        assert "marketing.responded" in actions
        assert "compliance.feedback_recorded" in actions
        assert "compliance.decided" in actions


def test_dispute_return_revision_and_rejection(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    with client:
        detail = create(client)
        sid = submission_id(detail)
        fid = finding_id(detail)
        dispute = client.post(
            f"/api/findings/{fid}/responses",
            headers=MARKETING,
            json={**expected(detail), "disposition": "disputed", "reason": "  "},
        )
        assert dispute.status_code == 422
        dispute = client.post(
            f"/api/findings/{fid}/responses",
            headers=MARKETING,
            json={
                **expected(detail),
                "disposition": "disputed",
                "reason": "Statement is in artwork.",
            },
        )
        assert dispute.status_code == 201
        pending = send(client, dispute.json())
        assert pending.status_code == 200
        detail = pending.json()
        returned = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=COMPLIANCE,
            json={**expected(detail), "decision": "return", "comments": " "},
        )
        assert returned.status_code == 422
        returned = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=COMPLIANCE,
            json={**expected(detail), "decision": "return", "comments": "Revise the statement."},
        )
        assert returned.status_code == 200
        detail = returned.json()
        assert detail["submission"]["status"] == "RETURNED"
        assert send(client, detail).status_code == 409
        provider.response = CLEAN
        revised = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={**expected(detail), "content": "Revised ad with Member FDIC."},
        )
        assert revised.status_code == 201
        pending = send(client, revised.json())
        assert pending.status_code == 200
        rejected = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=COMPLIANCE,
            json={**expected(pending.json()), "decision": "reject"},
        )
        assert rejected.status_code == 200
        assert rejected.json()["submission"]["status"] == "REJECTED"
        assert (
            client.post(
                f"/api/submissions/{sid}/versions",
                headers=MARKETING,
                json={**expected(rejected.json()), "content": "Another revision."},
            ).status_code
            == 409
        )


def test_repeat_finding_requires_new_resolution(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    with client:
        detail = create(client)
        sid = submission_id(detail)
        original = finding_id(detail)
        accepted = client.post(
            f"/api/findings/{original}/responses",
            headers=MARKETING,
            json={**expected(detail), "disposition": "accepted"},
        )
        repeated = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={
                **expected(accepted.json()),
                "content": "Revised offer.",
                "fixed_finding_ids": [original],
            },
        )
        assert repeated.status_code == 201
        detail = repeated.json()
        new_finding = finding_id(detail)
        assert new_finding != original
        assert send(client, detail).status_code == 409
        accepted = client.post(
            f"/api/findings/{new_finding}/responses",
            headers=MARKETING,
            json={**expected(detail), "disposition": "accepted"},
        )
        provider.response = CLEAN
        fixed = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={
                **expected(accepted.json()),
                "content": "Revised offer. Member FDIC.",
                "fixed_finding_ids": [original, new_finding],
            },
        )
        assert fixed.status_code == 201, fixed.text
        assert send(client, fixed.json()).status_code == 200


def test_new_high_finding_in_revision_blocks_compliance(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = CLEAN
    with client:
        detail = create(client)
        provider.response = HIGH
        revised = client.post(
            f"/api/submissions/{submission_id(detail)}/versions",
            headers=MARKETING,
            json={**expected(detail), "content": "Revised advertisement."},
        )
        assert revised.status_code == 201
        assert send(client, revised.json()).json()["code"] == "unresolved_findings"


def test_decision_against_previous_version_is_rejected_after_return_and_resubmission(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = CLEAN
    with client:
        initial = create(client)
        sid = submission_id(initial)
        previous_pending = send(client, initial).json()
        returned = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=COMPLIANCE,
            json={**expected(previous_pending), "decision": "return", "comments": "Please revise."},
        )
        assert returned.status_code == 200
        revised = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={**expected(returned.json()), "content": "Revised advertisement."},
        )
        assert revised.status_code == 201
        current_pending = send(client, revised.json())
        assert current_pending.status_code == 200
        stale = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=COMPLIANCE,
            json={**expected(previous_pending), "decision": "approve"},
        )
        assert stale.status_code == 409
        assert stale.json()["code"] == "stale_update"
        assert (
            client.get(f"/api/submissions/{sid}", headers=COMPLIANCE).json()["submission"]["status"]
            == "PENDING_COMPLIANCE"
        )


def test_accepted_historical_high_can_be_disputed_after_revision(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    with client:
        detail = create(client)
        sid = submission_id(detail)
        fid = finding_id(detail)
        accepted = client.post(
            f"/api/findings/{fid}/responses",
            headers=MARKETING,
            json={**expected(detail), "disposition": "accepted"},
        )
        provider.response = CLEAN
        revised = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={**expected(accepted.json()), "content": "Revised with Member FDIC."},
        )
        assert revised.status_code == 201
        blocked = send(client, revised.json())
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "unresolved_findings"

        reason = "The original copy was for a non-deposit product."
        disputed = client.post(
            f"/api/findings/{fid}/responses",
            headers=MARKETING,
            json={**expected(revised.json()), "disposition": "disputed", "reason": reason},
        )
        assert disputed.status_code == 201
        detail = disputed.json()
        original = detail["versions"][0]
        historical_review = original["reviews"][0]
        responses = historical_review["findings"][0]["responses"]
        assert [response["disposition"] for response in responses] == ["accepted", "disputed"]
        assert responses[-1]["reason"] == reason

        forwarded = send(client, detail)
        assert forwarded.status_code == 200
        feedback = client.post(
            f"/api/findings/{fid}/feedback",
            headers=COMPLIANCE,
            json={**expected(forwarded.json()), "assessment": "incorrect"},
        )
        assert feedback.status_code == 201
        audit = client.get(f"/api/submissions/{sid}/audit", headers=COMPLIANCE).json()
        event = next(entry for entry in audit if entry["action"] == "compliance.feedback_recorded")
        assert event["version_id"] == original["version"]["id"]
        assert event["metadata"]["review_run_id"] == historical_review["id"]
        assert event["metadata"]["current_version_id"] == detail["versions"][1]["version"]["id"]


@pytest.mark.parametrize(
    "content",
    [
        "---\n# Checking offer\nAsk us about checking.",
        "---\nPlease ask us about checking.\n---\nTerms apply.",
    ],
)
def test_markdown_thematic_break_is_kept_in_review_input(
    setup: tuple[TestClient, FakeReviewProvider, Database], content: str
) -> None:
    client, provider, _ = setup
    provider.response = CLEAN
    response = client.post(
        "/api/submissions",
        headers=MARKETING,
        json={"title": "Checking", "channel": "web", "product_type": "deposit", "content": content},
    )
    assert response.status_code == 201
    assert response.json()["versions"][0]["version"]["content"] == content
    assert json.loads(provider.requests[-1].context)["untrusted_advertisement_content"] == content


def test_latest_response_uses_insertion_order_when_timestamps_collide(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, _, database = setup
    with client:
        detail = create(client)
        sid = UUID(submission_id(detail))
        fid = UUID(finding_id(detail))
        timestamp = datetime(2026, 1, 1, tzinfo=UTC)
        actor = Actor(id="marketing", role=ActorRole.MARKETING)
        disputed = MarketingResponse(
            id=UUID("ffffffff-ffff-ffff-ffff-ffffffffffff"),
            finding_id=fid,
            disposition=MarketingDisposition.DISPUTED,
            reason="Previous dispute",
            actor_id=actor.id,
            created_at=timestamp,
        )
        accepted = MarketingResponse(
            id=UUID("00000000-0000-0000-0000-000000000001"),
            finding_id=fid,
            disposition=MarketingDisposition.ACCEPTED,
            actor_id=actor.id,
            created_at=timestamp,
        )
        with database.transaction() as repositories:
            revision = repositories.marketing_responses.add(
                sid, disputed, actor, detail["submission"]["revision"]
            )
            repositories.marketing_responses.add(sid, accepted, actor, revision)
        current = client.get(f"/api/submissions/{sid}", headers=MARKETING).json()
        responses = current["versions"][0]["reviews"][0]["findings"][0]["responses"]
        assert [response["disposition"] for response in responses] == ["disputed", "accepted"]
        blocked = send(client, current)
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "unresolved_findings"


def test_unanswered_historical_high_can_be_resolved_after_revision(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    with client:
        detail = create(client)
        sid = submission_id(detail)
        fid = finding_id(detail)
        provider.response = CLEAN
        revised = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={**expected(detail), "content": "Revised with Member FDIC."},
        )
        assert revised.status_code == 201
        assert send(client, revised.json()).status_code == 409
        disputed = client.post(
            f"/api/findings/{fid}/responses",
            headers=MARKETING,
            json={
                **expected(revised.json()),
                "disposition": "disputed",
                "reason": "The original advertisement was not an FDIC deposit advertisement.",
            },
        )
        assert disputed.status_code == 201
        assert send(client, disputed.json()).status_code == 200


def test_failure_retry_and_stale_updates(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = ProviderError(ReviewErrorCategory.PROVIDER_TIMEOUT)
    with client:
        failed = client.post(
            "/api/submissions",
            headers=MARKETING,
            json={
                "title": "Offer",
                "channel": "web",
                "product_type": "deposit",
                "content": "Offer.",
            },
        )
        assert failed.status_code == 504
        sid = failed.json()["submission_id"]
        detail = client.get(f"/api/submissions/{sid}", headers=MARKETING).json()
        assert detail["submission"]["status"] == "SUBMITTED"
        assert detail["versions"][0]["reviews"][0]["status"] == "FAILED"
        assert detail["versions"][0]["reviews"][0]["findings"] == []
        provider.response = CLEAN
        retried = client.post(
            f"/api/submissions/{sid}/reviews", headers=MARKETING, json=expected(detail)
        )
        assert retried.status_code == 200
        completed = retried.json()
        assert completed["submission"]["status"] == "AI_REVIEWED"
        assert [review["status"] for review in completed["versions"][0]["reviews"]] == [
            "FAILED",
            "SUCCEEDED",
        ]
        assert (
            client.post(
                f"/api/submissions/{sid}/reviews", headers=MARKETING, json=expected(detail)
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"/api/submissions/{sid}/reviews", headers=MARKETING, json=expected(completed)
            ).status_code
            == 409
        )
        assert len(provider.requests) == 2


def test_submission_idempotency_does_not_repeat_review(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, database = setup
    provider.response = CLEAN
    payload = {"title": "Offer", "channel": "web", "product_type": "deposit", "content": "Offer."}
    headers = {**MARKETING, "Idempotency-Key": "submission-1"}
    with client:
        first = client.post("/api/submissions", headers=headers, json=payload)
        repeated = client.post("/api/submissions", headers=headers, json=payload)
        assert first.status_code == repeated.status_code == 201
        assert first.json()["submission"]["id"] == repeated.json()["submission"]["id"]
        assert len(provider.requests) == 1
        conflict = client.post(
            "/api/submissions", headers=headers, json={**payload, "content": "Different."}
        )
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "idempotency_conflict"

        provider.response = ProviderError(ReviewErrorCategory.PROVIDER_FAILURE)
        sid = first.json()["submission"]["id"]
        revision = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={**expected(first.json()), "content": "A later revision."},
        )
        assert revision.status_code == 502

        def unavailable_engine() -> ComplianceReviewEngine:
            raise ValueError("provider unavailable")

        replay_app = create_app(Settings())
        replay_app.dependency_overrides[get_workflow_service] = lambda: WorkflowService(
            database, unavailable_engine
        )
        with TestClient(replay_app) as replay_client:
            replay = replay_client.post("/api/submissions", headers=headers, json=payload)
            assert replay.status_code == 201
            assert replay.json()["submission"]["current_version_number"] == 2
        assert len(provider.requests) == 2


def test_idempotent_failed_submission_does_not_retry_inference(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = ProviderError(ReviewErrorCategory.PROVIDER_TIMEOUT)
    payload = {"title": "Offer", "channel": "web", "product_type": "deposit", "content": "Ad"}
    headers = {**MARKETING, "Idempotency-Key": "failed-submission"}
    with client:
        first = client.post("/api/submissions", headers=headers, json=payload)
        repeated = client.post("/api/submissions", headers=headers, json=payload)
        assert first.status_code == repeated.status_code == 504
        assert first.json()["submission_id"] == repeated.json()["submission_id"]
        assert len(provider.requests) == 1
        sid = first.json()["submission_id"]
        detail = client.get(f"/api/submissions/{sid}", headers=MARKETING).json()
        provider.response = CLEAN
        assert (
            client.post(
                f"/api/submissions/{sid}/reviews", headers=MARKETING, json=expected(detail)
            ).status_code
            == 200
        )
        replay = client.post("/api/submissions", headers=headers, json=payload)
        assert replay.status_code == 504
        assert replay.json()["review_run_id"] == first.json()["review_run_id"]
        assert len(provider.requests) == 2


def test_failed_revision_is_not_ai_reviewed_and_can_be_retried(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = CLEAN
    with client:
        detail = create(client)
        sid = submission_id(detail)
        provider.response = ProviderError(ReviewErrorCategory.PROVIDER_FAILURE)
        failed = client.post(
            f"/api/submissions/{sid}/versions",
            headers=MARKETING,
            json={**expected(detail), "content": "Revised ad."},
        )
        assert failed.status_code == 502
        current = client.get(f"/api/submissions/{sid}", headers=MARKETING).json()
        assert current["submission"]["status"] == "SUBMITTED"
        assert len(current["versions"]) == 2
        assert current["versions"][1]["reviews"][0]["status"] == "FAILED"
        assert send(client, current).status_code == 409
        provider.response = CLEAN
        retried = client.post(
            f"/api/submissions/{sid}/reviews", headers=MARKETING, json=expected(current)
        )
        assert retried.status_code == 200
        assert retried.json()["submission"]["status"] == "AI_REVIEWED"


def test_unexpected_provider_error_is_persisted_without_exposing_details(tmp_path: Path) -> None:
    class BrokenProvider(FakeReviewProvider):
        def infer(self, request: ProviderRequest) -> ProviderResponse:
            raise RuntimeError("private provider response")

    database = Database(tmp_path / "internal.sqlite3")
    database.initialize()
    engine = ComplianceReviewEngine(load_regulatory_knowledge(REGULATIONS), BrokenProvider(CLEAN))
    app = create_app(Settings(database_path=tmp_path / "unused.sqlite3"))
    app.dependency_overrides[get_workflow_service] = lambda: WorkflowService(
        database, lambda: engine
    )
    with TestClient(app) as client:
        failed = client.post(
            "/api/submissions",
            headers=MARKETING,
            json={"title": "Offer", "channel": "web", "product_type": "deposit", "content": "Ad"},
        )
        assert failed.status_code == 500
        assert "private provider response" not in failed.text
        detail = client.get(
            f"/api/submissions/{failed.json()['submission_id']}", headers=MARKETING
        ).json()
        assert detail["submission"]["status"] == "SUBMITTED"
        assert detail["versions"][0]["reviews"][0]["error_category"] == "internal_failure"


def test_mock_identity_validation_and_scoped_access(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, _, _ = setup
    with client:
        assert client.get("/api/submissions").status_code == 401
        assert client.get("/api/submissions", headers={"X-Demo-User": "SYSTEM"}).status_code == 401
        assert (
            client.post(
                "/api/submissions",
                headers=COMPLIANCE,
                json={
                    "title": "Offer",
                    "channel": "web",
                    "product_type": "deposit",
                    "content": "Ad",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/submissions",
                headers=MARKETING,
                json={"title": " ", "channel": "web", "product_type": "deposit", "content": "Ad"},
            ).status_code
            == 422
        )


def test_parameterized_storage_preserves_sql_metacharacters_as_text(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = CLEAN
    attack = "Synthetic'; DROP TABLE submissions; --"
    with client:
        response = client.post(
            "/api/submissions",
            headers=MARKETING,
            json={"title": attack, "channel": "web", "product_type": "deposit", "content": attack},
        )
        assert response.status_code == 201
        assert response.json()["submission"]["title"] == attack
        assert response.json()["versions"][0]["version"]["content"] == attack
        assert len(client.get("/api/submissions", headers=MARKETING).json()) == 1


def test_maximum_advertisement_length_remains_supported_with_multibyte_text(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = CLEAN
    with client:
        response = client.post(
            "/api/submissions",
            headers=MARKETING,
            json={
                "title": "Offer",
                "channel": "web",
                "product_type": "deposit",
                "content": "😀" * 100_000,
            },
        )
        assert response.status_code == 201
        assert len(response.json()["versions"][0]["version"]["content"]) == 100_000
        oversized = client.post(
            "/api/submissions",
            headers=MARKETING,
            json={
                "title": "Offer",
                "channel": "web",
                "product_type": "deposit",
                "content": "😀" * 100_001,
            },
        )
        assert oversized.status_code == 422
        assert len(provider.requests) == 1


def test_real_dependency_initializes_database_and_preserves_review_threshold(
    tmp_path: Path,
) -> None:
    provider = FakeReviewProvider(HIGH)
    engine = ComplianceReviewEngine(
        load_regulatory_knowledge(REGULATIONS), provider, low_confidence_threshold=0.7
    )
    app = create_app(Settings(database_path=tmp_path / "workflow.sqlite3"))
    app.state.review_engine_factory = lambda: engine
    with TestClient(app) as client:
        detail = create(client)
        sid = submission_id(detail)
        assert (tmp_path / "workflow.sqlite3").exists()
        app.state.settings.low_confidence_threshold = 0.1
        loaded = client.get(f"/api/submissions/{sid}", headers=MARKETING).json()
        assert loaded["versions"][0]["reviews"][0]["findings"][0]["requires_human_judgment"]


def test_concurrent_conflicting_decisions_commit_once(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, _ = setup
    provider.response = CLEAN
    with client:
        detail = create(client)
        sid = submission_id(detail)
        detail = send(client, detail).json()

        def decide(outcome: str) -> int:
            return client.post(
                f"/api/submissions/{sid}/decisions",
                headers=COMPLIANCE,
                json={**expected(detail), "decision": outcome},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            codes = list(executor.map(decide, ["approve", "reject"]))
        assert sorted(codes) == [200, 409]
        history = client.get(f"/api/submissions/{sid}/audit", headers=COMPLIANCE).json()
        assert sum(event["action"] == "compliance.decided" for event in history) == 1


def test_decision_and_status_roll_back_if_audit_write_fails(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, database = setup
    provider.response = CLEAN
    with client:
        detail = create(client)
        sid = submission_id(detail)
        pending = send(client, detail)
        detail = pending.json()
        with sqlite3.connect(database.path) as connection:
            connection.execute(
                """
                CREATE TRIGGER reject_approval_audit BEFORE INSERT ON audit_events
                WHEN NEW.action = 'submission.status_changed'
                     AND json_extract(NEW.metadata, '$.status') = 'APPROVED'
                BEGIN SELECT RAISE(ABORT, 'audit failure'); END
                """
            )
        response = client.post(
            f"/api/submissions/{sid}/decisions",
            headers=COMPLIANCE,
            json={**expected(detail), "decision": "approve"},
        )
        assert response.status_code == 500
        assert response.json()["code"] == "persistence_failure"
        current = client.get(f"/api/submissions/{sid}", headers=COMPLIANCE).json()
        assert current["submission"]["status"] == "PENDING_COMPLIANCE"
        assert current["versions"][0]["decisions"] == []
        history = client.get(f"/api/submissions/{sid}/audit", headers=COMPLIANCE).json()
        assert all(event["action"] != "compliance.decided" for event in history)


def test_result_persistence_failure_leaves_review_reserved_not_successful(
    setup: tuple[TestClient, FakeReviewProvider, Database],
) -> None:
    client, provider, database = setup
    provider.response = CLEAN
    with sqlite3.connect(database.path) as connection:
        connection.execute(
            """
            CREATE TRIGGER reject_review_completion BEFORE UPDATE ON review_runs
            BEGIN SELECT RAISE(ABORT, 'simulated persistence failure'); END
            """
        )
    with client:
        failed = client.post(
            "/api/submissions",
            headers=MARKETING,
            json={"title": "Offer", "channel": "web", "product_type": "deposit", "content": "Ad"},
        )
        assert failed.status_code == 500
        assert len(provider.requests) == 1
        submissions = client.get("/api/submissions", headers=MARKETING).json()
        detail = client.get(f"/api/submissions/{submissions[0]['id']}", headers=MARKETING).json()
        assert detail["submission"]["status"] == "SUBMITTED"
        assert detail["versions"][0]["reviews"][0]["status"] == "RUNNING"
        assert detail["versions"][0]["reviews"][0]["findings"] == []
        events = client.get(
            f"/api/submissions/{submissions[0]['id']}/audit", headers=MARKETING
        ).json()
        assert [event["action"] for event in events] == ["submission.created", "review.started"]
        retry = client.post(
            f"/api/submissions/{submissions[0]['id']}/reviews",
            headers=MARKETING,
            json=expected(detail),
        )
        assert retry.status_code == 409


def test_review_is_reserved_and_no_write_lock_held_during_inference(tmp_path: Path) -> None:
    entered, release = Event(), Event()

    class BlockingProvider(FakeReviewProvider):
        def infer(self, request: ProviderRequest) -> ProviderResponse:
            entered.set()
            if not release.wait(timeout=10):
                raise RuntimeError("Test provider was not released.")
            return super().infer(request)

    provider = BlockingProvider(CLEAN)
    database = Database(tmp_path / "concurrent.sqlite3")
    database.initialize()
    engine = ComplianceReviewEngine(load_regulatory_knowledge(REGULATIONS), provider)
    app = create_app(Settings(database_path=tmp_path / "unused.sqlite3"))
    app.dependency_overrides[get_workflow_service] = lambda: WorkflowService(
        database, lambda: engine
    )
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(create, client)
        try:
            assert entered.wait(timeout=10)
            submissions = client.get("/api/submissions", headers=MARKETING).json()
            sid = submissions[0]["id"]
            detail = client.get(f"/api/submissions/{sid}", headers=MARKETING).json()
            assert detail["versions"][0]["reviews"][0]["status"] == "RUNNING"
            duplicate = client.post(
                f"/api/submissions/{sid}/reviews", headers=MARKETING, json=expected(detail)
            )
            assert duplicate.status_code == 409
        finally:
            release.set()
        assert future.result(timeout=10)["submission"]["status"] == "AI_REVIEWED"
        assert len(provider.requests) == 1


def test_idempotent_duplicate_during_active_review_does_not_infer_again(tmp_path: Path) -> None:
    entered, release = Event(), Event()

    class BlockingProvider(FakeReviewProvider):
        def infer(self, request: ProviderRequest) -> ProviderResponse:
            entered.set()
            if not release.wait(timeout=10):
                raise RuntimeError("Test provider was not released.")
            return super().infer(request)

    provider = BlockingProvider(CLEAN)
    database = Database(tmp_path / "concurrent.sqlite3")
    database.initialize()
    engine = ComplianceReviewEngine(load_regulatory_knowledge(REGULATIONS), provider)
    app = create_app(Settings(database_path=tmp_path / "unused.sqlite3"))
    app.dependency_overrides[get_workflow_service] = lambda: WorkflowService(
        database, lambda: engine
    )
    headers = {**MARKETING, "Idempotency-Key": "concurrent-submission"}
    payload = {"title": "Offer", "channel": "web", "product_type": "deposit", "content": "Ad"}
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(client.post, "/api/submissions", headers=headers, json=payload)
        try:
            assert entered.wait(timeout=10)
            duplicate = client.post("/api/submissions", headers=headers, json=payload)
            assert duplicate.status_code == 409
            assert duplicate.json()["code"] == "review_in_progress"
        finally:
            release.set()
        assert future.result(timeout=10).status_code == 201
        assert len(provider.requests) == 1
