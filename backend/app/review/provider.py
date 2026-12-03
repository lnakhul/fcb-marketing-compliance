"""Typed inference boundary and deterministic test provider."""

from dataclasses import dataclass
from typing import Protocol

from app.review.contracts import ReviewErrorCategory


@dataclass(frozen=True)
class ProviderRequest:
    instructions: str
    context: str


@dataclass(frozen=True)
class ProviderResponse:
    raw_output: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class ProviderConfiguration:
    timeout_seconds: float | None = None
    max_retries: int | None = None
    temperature: float | None = None


class ProviderError(Exception):
    """Categorized provider failure without unsafe provider details."""

    def __init__(self, category: ReviewErrorCategory) -> None:
        super().__init__(category.value)
        self.category = category


class ReviewProvider(Protocol):
    provider_name: str
    model_identifier: str
    configuration: ProviderConfiguration

    def infer(self, request: ProviderRequest) -> ProviderResponse:
        """Return raw structured output or raise a categorized provider error."""
        ...


class FakeReviewProvider:
    """Return a configured response or error without network calls."""

    provider_name = "fake"
    model_identifier = "deterministic-fixture"
    configuration = ProviderConfiguration()

    def __init__(self, response: ProviderResponse | ProviderError) -> None:
        self.response = response
        self.requests: list[ProviderRequest] = []

    def infer(self, request: ProviderRequest) -> ProviderResponse:
        self.requests.append(request)
        if isinstance(self.response, ProviderError):
            raise self.response
        return self.response
