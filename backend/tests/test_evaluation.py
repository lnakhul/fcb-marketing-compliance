"""Offline scoring, isolation, and artifact behavior."""

import json
import sys
from pathlib import Path

import pytest

from app.regulations.knowledge import load_regulatory_knowledge
from app.review.contracts import ReviewErrorCategory
from app.review.engine import ComplianceReviewEngine
from app.review.provider import FakeReviewProvider, ProviderError, ProviderResponse
from evaluation import __main__ as evaluation_cli
from evaluation.advertisements import AdvertisementDiscoveryError, discover_advertisements
from evaluation.runner import run_evaluation
from evaluation.scoring import (
    AdvertisementAnswer,
    ExpectedFinding,
    make_score,
    score_advertisement,
)

REGULATIONS = Path(__file__).resolve().parents[2] / "regulations"


def answer(
    expected: list[str], acceptable: list[str] | None = None, *, clean: bool = False
) -> AdvertisementAnswer:
    return AdvertisementAnswer(
        clean=clean,
        expected_findings=[ExpectedFinding(issue_code=code) for code in expected],
        also_acceptable=acceptable or [],
    )


def test_scoring_deduplicates_and_ignores_acceptable_alternatives() -> None:
    result = score_advertisement(
        ["A", "A", "ALT", "ALT", "UNEXPECTED"],
        answer(["A", "A", "MISSING"], ["ALT"]),
    )
    assert result.matched_codes == ("A",)
    assert result.acceptable_codes == ("ALT",)
    assert result.unexpected_codes == ("UNEXPECTED",)
    assert result.missing_codes == ("MISSING",)
    assert result.score.true_positives == 1
    assert result.score.false_positives == 1
    assert result.score.false_negatives == 1
    assert result.score.precision == 0.5
    assert result.score.recall == 0.5
    assert result.score.f1 == 0.5


def test_expected_takes_precedence_over_also_acceptable() -> None:
    result = score_advertisement(["A"], answer(["A"], ["A"]))
    assert result.score.true_positives == 1
    assert result.acceptable_codes == ()


def test_clean_advertisements_and_acceptable_finding_are_distinct() -> None:
    clean = score_advertisement([], answer([], clean=True))
    assert clean.remained_clean is True
    assert clean.score.false_positives == 0
    with_finding = score_advertisement(["ALT"], answer([], ["ALT"], clean=True))
    assert with_finding.remained_clean is False
    assert with_finding.score.false_positives == 0
    unexpected = score_advertisement(["X"], answer([], clean=True))
    assert unexpected.score.false_positives == 1


def test_zero_denominators_are_null_and_f1_uses_counts() -> None:
    empty = make_score(0, 0, 0)
    assert (empty.precision, empty.recall, empty.f1) == (None, None, None)
    missing = make_score(0, 0, 2)
    assert (missing.precision, missing.recall, missing.f1) == (None, 0, 0)
    unexpected = make_score(0, 2, 0)
    assert (unexpected.precision, unexpected.recall, unexpected.f1) == (0, None, 0)


def write_ad(directory: Path, ad_id: str, channel: str = "Marketing email") -> None:
    (directory / f"{ad_id}.md").write_text(
        f"---\nad_id: {ad_id}\nchannel: {channel}\nproduct: Deposit — Checking\n"
        "---\nSynthetic advertisement.\n",
        encoding="utf-8",
    )


def write_key(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "ads": {
                    "AD-A": {
                        "clean": False,
                        "expected_findings": [{"issue_code": "FDIC_MISSING_STATEMENT"}],
                        "also_acceptable": [],
                    },
                    "AD-B": {"clean": True, "expected_findings": [], "also_acceptable": []},
                }
            }
        ),
        encoding="utf-8",
    )


def fixture_engine(response: ProviderResponse | ProviderError) -> ComplianceReviewEngine:
    return ComplianceReviewEngine(
        load_regulatory_knowledge(REGULATIONS), FakeReviewProvider(response)
    )


def test_runner_saves_raw_output_before_scoring_and_excludes_unlabeled(tmp_path: Path) -> None:
    ads = tmp_path / "ads"
    ads.mkdir()
    write_ad(ads, "AD-A")
    write_ad(ads, "AD-B", "Printed branch flyer")
    write_ad(ads, "AD-C", "Newspaper print ad")
    key = tmp_path / "answers.json"
    write_key(key)
    finding = {
        "issue_code": "FDIC_MISSING_STATEMENT",
        "regulation": "12 CFR Part 328, Subpart A",
        "offending_text": None,
        "explanation": "The statement may be missing.",
        "suggested_fix": "Confirm and add the statement.",
        "severity": "high",
        "confidence": 0.8,
    }
    raw = json.dumps({"findings": [finding, finding]}, indent=4) + "\n"
    output = tmp_path / "run"
    engine = fixture_engine(ProviderResponse(raw, input_tokens=12, output_tokens=7))
    summary = run_evaluation(
        engine, advertisements_directory=ads, answer_key_path=key, output_directory=output
    )
    assert (summary.reviewed_count, summary.failed_count) == (3, 0)
    assert (output / "raw" / "AD-A.json").read_text() == raw
    metrics = json.loads((output / "metrics.json").read_text())
    assert metrics["evaluation_kind"] == "test_fixture"
    assert metrics["aggregate"]["true_positives"] == 1
    assert metrics["aggregate"]["false_positives"] == 1
    assert metrics["aggregate"]["recall"] == 1
    assert metrics["aggregate"]["f1"] == pytest.approx(2 / 3)
    assert metrics["coverage"]["labeled_scored"] == 2
    assert metrics["advertisements"]["AD-C"]["score"] is None
    assert metrics["advertisements"]["AD-B"]["remained_clean"] is False
    execution = json.loads((output / "execution.json").read_text())
    assert execution["configuration"]["model_identifier"] == "deterministic-fixture"
    assert execution["elapsed_ms"] >= 0
    metadata = execution["advertisements"]["AD-A"]["metadata"]
    assert metadata["model_identifier"] == "deterministic-fixture"
    assert metadata["prompt_version"] == "review_v5"
    assert metadata["regulatory_reference_hash"]
    assert (metadata["input_tokens"], metadata["output_tokens"]) == (12, 7)
    provider = engine.provider
    assert isinstance(provider, FakeReviewProvider)
    model_input = json.loads(provider.requests[0].context)
    assert model_input["advertisement_metadata"]["channel"] == "email"
    assert model_input["advertisement_metadata"]["product_description"] == "Deposit — Checking"
    assert "AD-A" not in provider.requests[0].context
    with pytest.raises(FileExistsError):
        run_evaluation(
            engine, advertisements_directory=ads, answer_key_path=key, output_directory=output
        )


def test_provider_failure_is_not_scored_as_clean_or_missing(tmp_path: Path) -> None:
    ads = tmp_path / "ads"
    ads.mkdir()
    write_ad(ads, "AD-A")
    write_ad(ads, "AD-B")
    key = tmp_path / "answers.json"
    write_key(key)
    output = tmp_path / "run"
    summary = run_evaluation(
        fixture_engine(ProviderError(ReviewErrorCategory.PROVIDER_TIMEOUT)),
        advertisements_directory=ads,
        answer_key_path=key,
        output_directory=output,
    )
    assert (summary.reviewed_count, summary.failed_count) == (0, 2)
    metrics = json.loads((output / "metrics.json").read_text())
    assert metrics["aggregate"]["false_negatives"] == 0
    assert metrics["aggregate"]["precision"] is None
    assert metrics["coverage"]["labeled_failed"] == 2
    assert metrics["coverage"]["labeled_scores_complete"] is False
    clean_result = metrics["advertisements"]["AD-B"]
    assert clean_result["known_clean"] is True
    assert clean_result["remained_clean"] is None
    assert clean_result["score"] is None
    assert clean_result["error_category"] == "provider_timeout"
    assert not list((output / "raw").iterdir())


def test_selection_and_failed_invalid_output_are_explicit(tmp_path: Path) -> None:
    ads = tmp_path / "ads"
    ads.mkdir()
    write_ad(ads, "AD-A")
    write_ad(ads, "AD-B")
    key = tmp_path / "answers.json"
    write_key(key)
    output = tmp_path / "run"
    summary = run_evaluation(
        fixture_engine(ProviderResponse("{bad output")),
        advertisements_directory=ads,
        answer_key_path=key,
        output_directory=output,
        selected_ids={"AD-A"},
    )
    assert summary.failed_count == 1
    assert (output / "raw" / "AD-A.txt").read_text() == "{bad output"
    record = json.loads((output / "results" / "AD-A.json").read_text())
    assert record["error_category"] == "invalid_model_output"
    assert not (output / "results" / "AD-B.json").exists()
    with pytest.raises(AdvertisementDiscoveryError):
        run_evaluation(
            fixture_engine(ProviderResponse('{"findings":[]}')),
            advertisements_directory=ads,
            answer_key_path=key,
            output_directory=tmp_path / "other",
            selected_ids={"UNKNOWN"},
        )


def test_partial_results_report_successful_labeled_coverage(tmp_path: Path) -> None:
    ads = tmp_path / "ads"
    ads.mkdir()
    write_ad(ads, "AD-A")
    write_ad(ads, "AD-B", "unsupported")
    key = tmp_path / "answers.json"
    write_key(key)
    output = tmp_path / "run"
    summary = run_evaluation(
        fixture_engine(ProviderResponse('{"findings":[]}')),
        advertisements_directory=ads,
        answer_key_path=key,
        output_directory=output,
    )
    assert (summary.reviewed_count, summary.failed_count) == (1, 1)
    metrics = json.loads((output / "metrics.json").read_text())
    assert metrics["coverage"]["labeled_scored"] == 1
    assert metrics["coverage"]["labeled_failed"] == 1
    assert metrics["coverage"]["labeled_scores_complete"] is False
    assert metrics["aggregate"]["false_negatives"] == 1


def test_duplicate_ids_and_invalid_input_are_not_silently_reviewed(tmp_path: Path) -> None:
    ads = tmp_path / "ads"
    ads.mkdir()
    write_ad(ads, "AD-A")
    (ads / "other.md").write_text("---\nad_id: AD-A\nchannel: web\nproduct: general\n---\nBody")
    with pytest.raises(AdvertisementDiscoveryError):
        discover_advertisements(ads)
    (ads / "other.md").write_text("---\nad_id: [invalid\n---\nBody")
    key = tmp_path / "answers.json"
    write_key(key)
    output = tmp_path / "run"
    summary = run_evaluation(
        fixture_engine(ProviderResponse('{"findings":[]}')),
        advertisements_directory=ads,
        answer_key_path=key,
        output_directory=output,
    )
    assert summary.failed_count == 1
    record = json.loads((output / "results" / "other.json").read_text())
    assert record["status"] == "FAILED"
    assert record["error_category"] == "invalid_advertisement"


def test_cli_runs_selected_and_all_with_fake_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ads = tmp_path / "ads"
    ads.mkdir()
    write_ad(ads, "AD-A")
    write_ad(ads, "AD-B")
    answer_directory = tmp_path / "answer_key"
    answer_directory.mkdir()
    write_key(answer_directory / "sample_answers.json")
    monkeypatch.setattr(evaluation_cli, "ROOT", tmp_path)
    monkeypatch.setattr(
        evaluation_cli,
        "create_review_engine",
        lambda settings: fixture_engine(ProviderResponse('{"findings":[]}')),
    )
    selected_output = tmp_path / "selected"
    monkeypatch.setattr(
        sys, "argv", ["evaluation", "--ad", "AD-A", "--output-dir", str(selected_output)]
    )
    assert evaluation_cli.main() == 0
    selected = json.loads((selected_output / "metrics.json").read_text())
    assert selected["coverage"]["selected"] == 1
    all_output = tmp_path / "all"
    monkeypatch.setattr(sys, "argv", ["evaluation", "--all", "--output-dir", str(all_output)])
    assert evaluation_cli.main() == 0
    all_results = json.loads((all_output / "metrics.json").read_text())
    assert all_results["coverage"]["selected"] == 2
    monkeypatch.setattr(
        evaluation_cli,
        "create_review_engine",
        lambda settings: fixture_engine(ProviderError(ReviewErrorCategory.PROVIDER_TIMEOUT)),
    )
    failed_output = tmp_path / "failed"
    monkeypatch.setattr(
        sys, "argv", ["evaluation", "--ad", "AD-A", "--output-dir", str(failed_output)]
    )
    assert evaluation_cli.main() == 1
    failed = json.loads((failed_output / "metrics.json").read_text())
    assert failed["coverage"]["failed"] == 1
