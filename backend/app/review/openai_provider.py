"""OpenAI SDK adapter; no workflow or validation decisions live here."""

import httpx
from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
    omit,
)
from openai.types.chat import ChatCompletion
from pydantic import ValidationError

from app.review.contracts import ModelReview, ReviewErrorCategory
from app.review.provider import (
    ProviderConfiguration,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
)


class OpenAIReviewProvider:
    provider_name = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model_identifier: str,
        timeout_seconds: float,
        max_retries: int,
        base_url: str | None = None,
        temperature: float | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not api_key.strip() or not model_identifier.strip():
            raise ValueError("An API key and model identifier are required.")
        if not 0 < timeout_seconds <= 300 or not 0 <= max_retries <= 3:
            raise ValueError("Invalid provider timeout or retry limit.")
        if temperature is not None and not 0 <= temperature <= 2:
            raise ValueError("Temperature must be between 0 and 2.")
        self.model_identifier = model_identifier
        self.temperature = temperature
        self.configuration = ProviderConfiguration(timeout_seconds, max_retries, temperature)
        self.client = OpenAI(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=max_retries,
            base_url=base_url,
            http_client=http_client,
        )

    def infer(self, request: ProviderRequest) -> ProviderResponse:
        try:
            completion = self.client.chat.completions.create(
                model=self.model_identifier,
                messages=[
                    {"role": "system", "content": request.instructions},
                    {"role": "user", "content": request.context},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "compliance_review",
                        "strict": True,
                        "schema": ModelReview.model_json_schema(),
                    },
                },
                temperature=self.temperature if self.temperature is not None else omit,
            )
        except APITimeoutError as error:
            raise ProviderError(ReviewErrorCategory.PROVIDER_TIMEOUT) from error
        except RateLimitError as error:
            raise ProviderError(ReviewErrorCategory.PROVIDER_RATE_LIMIT) from error
        except (AuthenticationError, PermissionDeniedError) as error:
            raise ProviderError(ReviewErrorCategory.PROVIDER_AUTHENTICATION) from error
        except (APIConnectionError, APIError) as error:
            raise ProviderError(ReviewErrorCategory.PROVIDER_FAILURE) from error
        try:
            completion = ChatCompletion.model_validate(completion.model_dump(warnings=False))
        except ValidationError as error:
            raise ProviderError(ReviewErrorCategory.INVALID_MODEL_OUTPUT) from error
        if not completion.choices:
            raise ProviderError(ReviewErrorCategory.INVALID_MODEL_OUTPUT)
        choice = completion.choices[0]
        if (
            choice.finish_reason != "stop"
            or choice.message.refusal
            or choice.message.content is None
        ):
            raise ProviderError(ReviewErrorCategory.INVALID_MODEL_OUTPUT)
        usage = completion.usage
        return ProviderResponse(
            raw_output=choice.message.content,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
        )
