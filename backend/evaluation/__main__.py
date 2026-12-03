"""Command-line entry point for offline model evaluation."""

import argparse
import logging
import sys
from pathlib import Path

from app.config import get_settings
from app.regulations.knowledge import RegulatoryKnowledgeError
from app.review.factory import create_review_engine
from evaluation.advertisements import AdvertisementDiscoveryError
from evaluation.runner import run_evaluation
from evaluation.scoring import AnswerKeyError

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run offline marketing compliance evaluation.")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument(
        "--all", action="store_true", help="Review every Markdown advertisement."
    )
    selection.add_argument("--ad", action="append", metavar="ID", help="Review an ID; repeatable.")
    parser.add_argument("--output-dir", type=Path, required=True, help="New output directory.")
    parser.add_argument("--ads-dir", type=Path, default=ROOT / "ads")
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        engine = create_review_engine(get_settings())
        summary = run_evaluation(
            engine,
            advertisements_directory=arguments.ads_dir,
            answer_key_path=ROOT / "answer_key" / "sample_answers.json",
            output_directory=arguments.output_dir,
            selected_ids=set(arguments.ad) if arguments.ad is not None else None,
        )
    except (
        AnswerKeyError,
        AdvertisementDiscoveryError,
        RegulatoryKnowledgeError,
        OSError,
        ValueError,
    ) as error:
        print(f"Evaluation failed: {error}", file=sys.stderr)
        return 2
    print(
        f"Reviewed {summary.reviewed_count}; failed {summary.failed_count}. "
        f"Artifacts: {summary.output_directory}"
    )
    return 1 if summary.failed_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
