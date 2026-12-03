"""Exercise the official SDK adapter using an in-process HTTP transport."""

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from app.regulations.knowledge import load_regulatory_knowledge
from app.review.advertisement import normalize_advertisement
from app.review.contracts import ReviewErrorCategory, SuccessfulReview
from app.review.engine import ComplianceReviewEngine
from app.review.openai_provider import OpenAIReviewProvider
from app.review.provider import ProviderError, ProviderRequest


def adapter(
    handler: Callable[[httpx.Request], httpx.Response], retries: int = 0
) -> OpenAIReviewProvider:
    return OpenAIReviewProvider(
        api_key="fixture-key",
        model_identifier="fixture-model",
        timeout_seconds=1,
        max_retries=retries,
        base_url="https://provider.invalid/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def completion_response(content: str) -> dict[str, object]:
    return {
        "id": "test",
        "object": "chat.completion",
        "created": 1,
        "model": "fixture-model",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
    }


def test_sdk_sends_strict_schema_and_returns_raw_output_and_usage() -> None:
    calls: list[dict[str, object]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        return httpx.Response(200, json=completion_response('{"findings":[]}'))

    provider = adapter(handle)
    response = provider.infer(ProviderRequest(instructions="system", context="context"))
    assert response.raw_output == '{"findings":[]}'
    assert (response.input_tokens, response.output_tokens) == (10, 3)
    request = calls[0]
    assert request["model"] == "fixture-model"
    response_format = request["response_format"]
    assert isinstance(response_format, dict)
    schema_config = response_format["json_schema"]
    assert response_format["type"] == "json_schema"
    assert schema_config["strict"] is True
    schema = schema_config["schema"]
    assert schema["required"] == ["findings"]
    assert schema["additionalProperties"] is False
    assert "temperature" not in request
    provider.client.close()


def test_review_engine_with_sdk_adapter_and_mock_transport() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=completion_response('{"findings":[]}'))

    provider = adapter(handle)
    regulations = Path(__file__).resolve().parents[2] / "regulations"
    engine = ComplianceReviewEngine(load_regulatory_knowledge(regulations), provider)
    advertisement = normalize_advertisement(
        "A general message.", title="Example", channel="web", product_type="general"
    )
    result = engine.review_advertisement(advertisement)
    assert isinstance(result, SuccessfulReview)
    assert result.findings == ()
    assert result.metadata.provider == "openai"
    assert result.metadata.input_tokens == 10
    assert result.metadata.timeout_seconds == 1
    provider.client.close()


@pytest.mark.parametrize(
    ("status", "category"),
    [
        (401, ReviewErrorCategory.PROVIDER_AUTHENTICATION),
        (403, ReviewErrorCategory.PROVIDER_AUTHENTICATION),
        (429, ReviewErrorCategory.PROVIDER_RATE_LIMIT),
        (500, ReviewErrorCategory.PROVIDER_FAILURE),
    ],
)
def test_sdk_errors_are_categorized_without_exposing_provider_details(
    status: int, category: ReviewErrorCategory
) -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, json={"error": {"message": "secret provider detail"}})

    provider = adapter(handle)
    with pytest.raises(ProviderError) as caught:
        provider.infer(ProviderRequest(instructions="system", context="context"))
    assert caught.value.category == category
    assert "secret provider detail" not in str(caught.value)
    assert calls == 1
    provider.client.close()


def test_sdk_timeout_is_categorized() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("private timeout detail", request=request)

    provider = adapter(handle)
    with pytest.raises(ProviderError) as caught:
        provider.infer(ProviderRequest(instructions="system", context="context"))
    assert caught.value.category == ReviewErrorCategory.PROVIDER_TIMEOUT
    provider.client.close()


def test_sdk_retries_only_up_to_configured_bound() -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429, headers={"retry-after": "0"}, json={"error": {"message": "rate limited"}}
        )

    provider = adapter(handle, retries=1)
    with pytest.raises(ProviderError) as caught:
        provider.infer(ProviderRequest(instructions="system", context="context"))
    assert caught.value.category == ReviewErrorCategory.PROVIDER_RATE_LIMIT
    assert calls == 2
    provider.client.close()


def test_sdk_does_not_retry_authentication_failure() -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(401, json={"error": {"message": "unauthorized"}})

    provider = adapter(handle, retries=2)
    with pytest.raises(ProviderError) as caught:
        provider.infer(ProviderRequest(instructions="system", context="context"))
    assert caught.value.category == ReviewErrorCategory.PROVIDER_AUTHENTICATION
    assert calls == 1
    provider.client.close()


def test_refusal_or_truncated_response_is_not_clean() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        response = completion_response('{"findings":[]}')
        response["choices"] = [
            {"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": ""}}
        ]
        return httpx.Response(200, json=response)

    provider = adapter(handle)
    with pytest.raises(ProviderError) as caught:
        provider.infer(ProviderRequest(instructions="system", context="context"))
    assert caught.value.category == ReviewErrorCategory.INVALID_MODEL_OUTPUT
    provider.client.close()


def test_malformed_provider_envelope_is_not_clean() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        response = completion_response('{"findings":[]}')
        response["choices"] = [42]
        return httpx.Response(200, json=response)

    provider = adapter(handle)
    with pytest.raises(ProviderError) as caught:
        provider.infer(ProviderRequest(instructions="system", context="context"))
    assert caught.value.category == ReviewErrorCategory.INVALID_MODEL_OUTPUT
    provider.client.close()
