import asyncio
import httpx

from unittest.mock import AsyncMock, MagicMock

from anthropic import (
    APIConnectionError,
    APITimeoutError,
    RateLimitError,
    InternalServerError,
    BadRequestError,
    AuthenticationError,
    PermissionDeniedError,
    APIStatusError
)

from app.providers.anthropic_provider import AnthropicProvider
from app.models.schemas import ChatRequest, ChatMessage

from app.core.exceptions import (
    ProviderError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderUnavailableError,
    ProviderInvalidRequestError,
    ProviderAuthenticationError,
    ProviderPermissionError
)


def create_request():

    return ChatRequest(
        model="claude-test-model",
        messages=[
            ChatMessage(
                role="user",
                content="Hello"
            )
        ]
    )


def create_http_response(status_code):

    request = httpx.Request(
        "POST",
        "https://api.anthropic.com/v1/messages"
    )

    return httpx.Response(
        status_code=status_code,
        request=request,
        json={"error": {"message": "Simulated error"}}
    )


TEST_CASES = [
    (400, BadRequestError, ProviderInvalidRequestError),
    (401, AuthenticationError, ProviderAuthenticationError),
    (403, PermissionDeniedError, ProviderPermissionError),
    (404, APIStatusError, ProviderError),
    (422, APIStatusError, ProviderInvalidRequestError),
    (429, RateLimitError, ProviderRateLimitError),
    (500, InternalServerError, ProviderUnavailableError),
    (502, InternalServerError, ProviderUnavailableError),
    (503, InternalServerError, ProviderUnavailableError),
    (504, InternalServerError, ProviderUnavailableError),
]


async def test_http_errors():

    for status_code, sdk_exception, expected_exception in TEST_CASES:

        response = create_http_response(status_code)

        error = sdk_exception(
            "Simulated Anthropic error",
            response=response,
            body=None
        )

        provider = AnthropicProvider.__new__(AnthropicProvider)
        provider.client = MagicMock()

        provider.client.messages.create = AsyncMock(
            side_effect=error
        )

        try:
            await provider.generate(create_request())

        except ProviderError as caught:

            assert type(caught) is expected_exception, (
                f"HTTP {status_code}: Expected "
                f"{expected_exception.__name__}, "
                f"got {type(caught).__name__}"
            )

            print(
                f"HTTP {status_code}: PASS "
                f"({type(caught).__name__})"
            )

        else:
            raise AssertionError(
                f"HTTP {status_code}: Expected an exception"
            )


async def test_connection_error():

    request = httpx.Request(
        "POST",
        "https://api.anthropic.com/v1/messages"
    )

    error = APIConnectionError(
        message="Simulated connection failure",
        request=request
    )

    await test_transport_error(
        error,
        ProviderConnectionError,
        "Connection Error"
    )


async def test_timeout_error():

    request = httpx.Request(
        "POST",
        "https://api.anthropic.com/v1/messages"
    )

    error = APITimeoutError(request=request)

    await test_transport_error(
        error,
        ProviderTimeoutError,
        "Timeout Error"
    )


async def test_transport_error(
    error,
    expected_exception,
    test_name
):

    provider = AnthropicProvider.__new__(AnthropicProvider)
    provider.client = MagicMock()

    provider.client.messages.create = AsyncMock(
        side_effect=error
    )

    try:
        await provider.generate(create_request())

    except ProviderError as caught:

        assert type(caught) is expected_exception, (
            f"{test_name}: Expected "
            f"{expected_exception.__name__}, "
            f"got {type(caught).__name__}"
        )

        print(
            f"{test_name}: PASS "
            f"({type(caught).__name__})"
        )

    else:
        raise AssertionError(
            f"{test_name}: Expected an exception"
        )


async def main():

    await test_http_errors()
    await test_connection_error()
    await test_timeout_error()

    print("\nAll Anthropic error handling tests passed!")


if __name__ == "__main__":
    asyncio.run(main())