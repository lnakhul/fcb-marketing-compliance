"""Deterministic issue-code matching against labeled advertisements."""

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator


class AnswerKeyError(ValueError):
    """The evaluation answer key is missing or malformed."""


class ExpectedFinding(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True)
    issue_code: str


class AdvertisementAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True)
    clean: bool
    expected_findings: list[ExpectedFinding]
    also_acceptable: list[str]

    @model_validator(mode="after")
    def validate_answer(self) -> "AdvertisementAnswer":
        if self.clean and self.expected_findings:
            raise ValueError("A clean advertisement cannot have expected findings.")
        if any(not entry.issue_code.strip() for entry in self.expected_findings) or any(
            not code.strip() for code in self.also_acceptable
        ):
            raise ValueError("Issue codes must not be blank.")
        return self


class AnswerKey(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, strict=True)
    ads: dict[str, AdvertisementAnswer]


def load_answer_key(path: Path) -> AnswerKey:
    """Load labeled answers strictly inside the offline evaluation package."""
    try:
        contents = path.read_text(encoding="utf-8")
        key = AnswerKey.model_validate(json.loads(contents))
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as error:
        raise AnswerKeyError("Unable to load a valid evaluation answer key.") from error
    if not key.ads:
        raise AnswerKeyError("The evaluation answer key contains no labeled advertisements.")
    return key


@dataclass(frozen=True)
class Score:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float | None
    recall: float | None
    f1: float | None


def make_score(true_positives: int, false_positives: int, false_negatives: int) -> Score:
    """Use null for an undefined ratio, including F1 when its denominator is zero."""
    if min(true_positives, false_positives, false_negatives) < 0:
        raise ValueError("Evaluation counts cannot be negative.")
    precision_denominator = true_positives + false_positives
    recall_denominator = true_positives + false_negatives
    f1_denominator = 2 * true_positives + false_positives + false_negatives
    return Score(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=true_positives / precision_denominator if precision_denominator else None,
        recall=true_positives / recall_denominator if recall_denominator else None,
        f1=2 * true_positives / f1_denominator if f1_denominator else None,
    )


@dataclass(frozen=True)
class AdvertisementScore:
    score: Score
    matched_codes: tuple[str, ...]
    unexpected_codes: tuple[str, ...]
    missing_codes: tuple[str, ...]
    acceptable_codes: tuple[str, ...]
    known_clean: bool
    remained_clean: bool | None


def score_advertisement(
    predicted_codes: list[str], answer: AdvertisementAnswer
) -> AdvertisementScore:
    """Deduplicate codes for one ad; acceptable alternatives are ignored in scoring."""
    predicted = set(predicted_codes)
    expected = {finding.issue_code for finding in answer.expected_findings}
    acceptable = set(answer.also_acceptable) - expected
    matched = predicted & expected
    unexpected = predicted - expected - acceptable
    missing = expected - predicted
    ignored = predicted & acceptable
    return AdvertisementScore(
        score=make_score(len(matched), len(unexpected), len(missing)),
        matched_codes=tuple(sorted(matched)),
        unexpected_codes=tuple(sorted(unexpected)),
        missing_codes=tuple(sorted(missing)),
        acceptable_codes=tuple(sorted(ignored)),
        known_clean=answer.clean,
        remained_clean=not predicted if answer.clean else None,
    )
