import asyncio
import httpx

from app.providers.ollama_provider import OllamaProvider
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


TEST_CASES = [
    (400, ProviderInvalidRequestError),
    (401, ProviderAuthenticationError),
    (403, ProviderPermissionError),
    (404, ProviderError),
    (422, ProviderInvalidRequestError),
    (429, ProviderRateLimitError),
    (500, ProviderUnavailableError),
    (502, ProviderUnavailableError),
    (503, ProviderUnavailableError),
    (504, ProviderUnavailableError),
    
    
    
]


def create_request():

    return ChatRequest(
        model="llama3.2",
        messages=[
            ChatMessage(
                role="user",
                content="Hello"
            )
        ]
    )


async def test_http_errors():

    for status_code, expected_exception in TEST_CASES:

        def mock_handler(request):
            return httpx.Response(
                status_code=status_code,
                json={"error": "Simulated provider error"}
            )

        provider = OllamaProvider()

        await provider.client.aclose()

        provider.client = httpx.AsyncClient(
            base_url="http://localhost:11434",
            transport=httpx.MockTransport(mock_handler)
        )

        try:
            try:
                await provider.generate(create_request())

            except ProviderError as error:

                assert type(error) is expected_exception, (
                    f"HTTP {status_code}: "
                    f"Expected {expected_exception.__name__}, "
                    f"got {type(error).__name__}"
                )

                print(
                    f"HTTP {status_code}: PASS "
                    f"({type(error).__name__})"
                )

            else:
                raise AssertionError(
                    f"HTTP {status_code}: Expected an exception"
                )

        finally:
            await provider.client.aclose()


async def test_connection_error():

    def mock_handler(request):
        raise httpx.ConnectError(
            "Simulated connection failure"
        )

    await test_transport_error(
        mock_handler,
        ProviderConnectionError,
        "Connection Error"
    )


async def test_timeout_error():

    def mock_handler(request):
        raise httpx.ReadTimeout(
            "Simulated timeout"
        )

    await test_transport_error(
        mock_handler,
        ProviderTimeoutError,
        "Timeout Error"
    )


async def test_transport_error(
    handler,
    expected_exception,
    test_name
):

    provider = OllamaProvider()

    await provider.client.aclose()

    provider.client = httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler)
    )

    try:
        try:
            await provider.generate(create_request())

        except ProviderError as error:

            assert type(error) is expected_exception, (
                f"{test_name}: Expected "
                f"{expected_exception.__name__}, "
                f"got {type(error).__name__}"
            )

            print(
                f"{test_name}: PASS "
                f"({type(error).__name__})"
            )

        else:
            raise AssertionError(
                f"{test_name}: Expected an exception"
            )

    finally:
        await provider.client.aclose()


async def main():

    await test_http_errors()
    await test_connection_error()
    await test_timeout_error()

    print("\nAll Ollama error handling tests passed!")


if __name__ == "__main__":
    asyncio.run(main())