"""Run offline reviews and persist unmodified outputs before scoring."""

import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from pydantic import TypeAdapter

from app.review.advertisement import AdvertisementInputError
from app.review.contracts import FailedReview, ReviewMetadata, SuccessfulReview
from app.review.engine import ComplianceReviewEngine
from evaluation.advertisements import (
    AdvertisementDiscoveryError,
    discover_advertisements,
    normalize_evaluation_advertisement,
)
from evaluation.scoring import AdvertisementScore, load_answer_key, make_score, score_advertisement

logger = logging.getLogger("fcb.evaluation")


@dataclass(frozen=True)
class EvaluationSummary:
    output_directory: Path
    failed_count: int
    reviewed_count: int


def _write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


def run_evaluation(
    engine: ComplianceReviewEngine,
    *,
    advertisements_directory: Path,
    answer_key_path: Path,
    output_directory: Path,
    selected_ids: set[str] | None = None,
) -> EvaluationSummary:
    """Review selected ads, recording failures and scoring only successful labeled ads."""
    advertisements = discover_advertisements(advertisements_directory)
    if selected_ids is not None:
        if not selected_ids:
            raise AdvertisementDiscoveryError("At least one advertisement must be selected.")
        if selected_ids - advertisements.keys():
            raise AdvertisementDiscoveryError("One or more selected advertisement IDs are missing.")
        advertisements = {
            ad_id: advertisement
            for ad_id, advertisement in advertisements.items()
            if ad_id in selected_ids
        }
    answer_key = load_answer_key(answer_key_path)
    output_directory.mkdir(parents=True, exist_ok=False)
    raw_directory = output_directory / "raw"
    records_directory = output_directory / "results"
    raw_directory.mkdir()
    records_directory.mkdir()
    started_at = datetime.now(UTC)
    started = perf_counter()
    evaluation_kind = (
        "test_fixture" if engine.provider.provider_name == "fake" else "model_evaluation"
    )
    results: dict[str, dict[str, object]] = {}
    execution: dict[str, dict[str, object]] = {}
    scores: list[AdvertisementScore] = []
    failed_count = 0
    reviewed_count = 0
    labeled_count = sum(ad_id in answer_key.ads for ad_id in advertisements)
    failed_labeled_count = 0
    metadata_adapter = TypeAdapter(ReviewMetadata)

    for ad_id, source in advertisements.items():
        answer = answer_key.ads.get(ad_id)
        review: SuccessfulReview | FailedReview | None = None
        error_category: str | None = None
        error_detail: str | None = None
        try:
            advertisement = normalize_evaluation_advertisement(source)
        except AdvertisementInputError as error:
            error_category = "invalid_advertisement"
            error_detail = str(error)
        else:
            try:
                review = engine.review_advertisement(advertisement)
            except Exception as error:
                # This boundary records unexpected failures per ad without logging input or secrets.
                logger.error(
                    "Review failed for %s: internal error (%s)", ad_id, type(error).__name__
                )
                error_category = "internal_error"
                error_detail = "Unexpected internal review failure."

        raw_path: str | None = None
        if review is not None and review.raw_output is not None:
            extension = "json" if isinstance(review, SuccessfulReview) else "txt"
            raw_file = raw_directory / f"{ad_id}.{extension}"
            with raw_file.open("x", encoding="utf-8", newline="") as output:
                output.write(review.raw_output)
            raw_path = f"raw/{raw_file.name}"

        score: AdvertisementScore | None = None
        if isinstance(review, SuccessfulReview):
            reviewed_count += 1
            if answer is not None:
                score = score_advertisement(
                    [finding.issue_code for finding in review.findings], answer
                )
                scores.append(score)
        else:
            failed_count += 1
            if answer is not None:
                failed_labeled_count += 1
            if isinstance(review, FailedReview):
                error_category = review.error_category.value
                error_detail = review.error_detail

        result_record: dict[str, object] = {
            "ad_id": ad_id,
            "advertisement_hash": sha256(source.original_text.encode("utf-8")).hexdigest()
            if source.original_text is not None
            else None,
            "status": "SUCCEEDED" if isinstance(review, SuccessfulReview) else "FAILED",
            "labeled": answer is not None,
            "known_clean": answer.clean if answer is not None else None,
            "remained_clean": score.remained_clean if score is not None else None,
            "score": asdict(score) if score is not None else None,
            "raw_output_file": raw_path,
            "error_category": error_category,
            "error_detail": error_detail,
        }
        execution_record: dict[str, object] = {
            "status": result_record["status"],
            "advertisement_hash": result_record["advertisement_hash"],
            "metadata": metadata_adapter.dump_python(review.metadata, mode="json")
            if review is not None
            else None,
            "error_category": error_category,
        }
        results[ad_id] = result_record
        execution[ad_id] = execution_record
        _write_json(records_directory / f"{ad_id}.json", result_record)

    aggregate = make_score(
        sum(score.score.true_positives for score in scores),
        sum(score.score.false_positives for score in scores),
        sum(score.score.false_negatives for score in scores),
    )
    coverage = {
        "selected": len(advertisements),
        "reviewed": reviewed_count,
        "failed": failed_count,
        "labeled_selected": labeled_count,
        "labeled_scored": len(scores),
        "labeled_failed": failed_labeled_count,
        "labeled_scores_complete": failed_labeled_count == 0,
    }
    _write_json(
        output_directory / "metrics.json",
        {
            "evaluation_kind": evaluation_kind,
            "coverage": coverage,
            "aggregate": asdict(aggregate),
            "advertisements": results,
        },
    )
    _write_json(
        output_directory / "execution.json",
        {
            "evaluation_kind": evaluation_kind,
            "started_at": started_at.isoformat(),
            "completed_at": datetime.now(UTC).isoformat(),
            "elapsed_ms": round((perf_counter() - started) * 1000),
            "configuration": {
                "provider": engine.provider.provider_name,
                "model_identifier": engine.provider.model_identifier,
                "prompt_version": engine.prompt_version,
                "prompt_hash": engine.prompt_hash,
                "regulatory_reference_hash": engine.knowledge.reference_hash,
                "taxonomy_version": engine.knowledge.taxonomy.version,
                "taxonomy_hash": engine.knowledge.taxonomy_hash,
                "low_confidence_threshold": engine.low_confidence_threshold,
                **asdict(engine.provider.configuration),
            },
            "advertisements": execution,
        },
    )
    return EvaluationSummary(output_directory, failed_count, reviewed_count)
