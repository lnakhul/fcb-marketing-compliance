"""Explicit construction of the configured production review engine."""

from app.config import Settings
from app.regulations.knowledge import load_regulatory_knowledge
from app.review.engine import ComplianceReviewEngine
from app.review.openai_provider import OpenAIReviewProvider


def create_review_engine(settings: Settings) -> ComplianceReviewEngine:
    """Validate knowledge and configure the selected provider without making a request."""
    knowledge = load_regulatory_knowledge(settings.regulations_path)
    if settings.openai_api_key is None:
        raise ValueError("FCB_OPENAI_API_KEY is required for the OpenAI review provider.")
    provider = OpenAIReviewProvider(
        api_key=settings.openai_api_key.get_secret_value(),
        model_identifier=settings.review_model,
        timeout_seconds=settings.review_timeout_seconds,
        max_retries=settings.review_max_retries,
        base_url=settings.openai_base_url,
        temperature=settings.review_temperature,
    )
    return ComplianceReviewEngine(
        knowledge, provider, low_confidence_threshold=settings.low_confidence_threshold
    )
