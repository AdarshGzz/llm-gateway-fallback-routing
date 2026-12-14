import asyncio
import time

from unittest.mock import AsyncMock, MagicMock

from app.services.llm_service import LLMService
from app.models.schemas import (
    ChatRequest,
    ChatMessage,
    ChatResponse,
    TokenUsage
)

from app.core.exceptions import (
    ProviderConnectionError,
    ProviderInvalidRequestError,
    ProviderTimeoutError
)


# Helper function to create test requests
def create_request(content: str) -> ChatRequest:

    return ChatRequest(
        model="general-chat",
        messages=[
            ChatMessage(
                role="user",
                content=content
            )
        ]
    )


# Helper function to create mock responses
def create_response(
    provider_name: str,
    content: str
) -> ChatResponse:

    return ChatResponse(
        provider=provider_name,
        model="test-model",
        content=content,
        usage=TokenUsage(
            input_tokens=10,
            output_tokens=20,
            total_tokens=30
        )
    )


# Test 1: Primary succeeds after two retries
async def test_retry_success():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=[
            ProviderConnectionError("First failure"),
            ProviderConnectionError("Second failure"),
            create_response(
                "mock-primary",
                "Success after retries"
            )
        ]
    )

    fallback = MagicMock()
    fallback.generate = AsyncMock()

    router = MagicMock()

    router.resolve.return_value = [
        (primary, "primary-model"),
        (fallback, "fallback-model")
    ]

    service = LLMService(router)

    response = await service.generate(
        create_request("Test retry success"),
        request_id="retry-test-001"
    )

    assert response.provider == "mock-primary"
    assert response.content == "Success after retries"

    assert primary.generate.await_count == 3
    fallback.generate.assert_not_awaited()

    print("Test 1: Retry success after 2 failures: PASS")
    print("Primary provider attempts:", primary.generate.await_count)


# Test 2: Retries exhausted, fallback succeeds
async def test_retry_exhaustion_fallback():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=ProviderConnectionError(
            "Primary provider unavailable"
        )
    )

    fallback = MagicMock()

    fallback.generate = AsyncMock(
        return_value=create_response(
            "mock-fallback",
            "Success from fallback"
        )
    )

    router = MagicMock()

    router.resolve.return_value = [
        (primary, "primary-model"),
        (fallback, "fallback-model")
    ]

    service = LLMService(router)

    response = await service.generate(
        create_request("Test retry exhaustion"),
        request_id="retry-test-002"
    )

    assert response.provider == "mock-fallback"
    assert response.content == "Success from fallback"

    assert primary.generate.await_count == 3
    assert fallback.generate.await_count == 1

    print("Test 2: Retry exhaustion -> Fallback success: PASS")
    print("Primary attempts:", primary.generate.await_count)
    print("Fallback attempts:", fallback.generate.await_count)


# Test 3: Non-retryable errors stop execution
async def test_non_retryable_error():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=ProviderInvalidRequestError(
            "Invalid request"
        )
    )

    fallback = MagicMock()
    fallback.generate = AsyncMock()

    router = MagicMock()

    router.resolve.return_value = [
        (primary, "primary-model"),
        (fallback, "fallback-model")
    ]

    service = LLMService(router)

    try:
        await service.generate(
            create_request("Test non-retryable error"),
            request_id="retry-test-003"
        )

    except ProviderInvalidRequestError:

        assert primary.generate.await_count == 1
        fallback.generate.assert_not_awaited()

        print(
            "Test 3: Non-retryable error stops retries "
            "and fallback: PASS"
        )

    else:
        raise AssertionError(
            "Expected ProviderInvalidRequestError"
        )


# Test 4: Gateway deadline interrupts retries
async def test_deadline_during_retries():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=ProviderConnectionError(
            "Simulated provider failure"
        )
    )

    fallback = MagicMock()
    fallback.generate = AsyncMock()

    router = MagicMock()

    router.resolve.return_value = [
        (primary, "primary-model"),
        (fallback, "fallback-model")
    ]

    service = LLMService(router)

    # Override timeout for testing only
    service.gateway_timeout = 0.3

    request = create_request(
        "Test deadline during retries"
    )

    start_time = time.perf_counter()

    try:
        await service.generate(
            request,
            request_id="retry-deadline-001"
        )

    except ProviderTimeoutError as error:

        elapsed = time.perf_counter() - start_time

        assert str(error) == (
            "Gateway request deadline exceeded"
        )

        assert elapsed < 1.0, (
            f"Gateway exceeded deadline: {elapsed:.3f}s"
        )

        # Initial attempt + first retry
        assert primary.generate.await_count == 2

        # Deadline should prevent fallback
        fallback.generate.assert_not_awaited()

        print(
            "Test 4: Gateway deadline interrupted retries: PASS"
        )

        print(
            f"Execution time: {elapsed:.3f} seconds"
        )

        print(
            "Primary attempts:",
            primary.generate.await_count
        )

    else:
        raise AssertionError(
            "Expected ProviderTimeoutError"
        )


# Run all tests
async def main():

    print("\nStarting LLM Gateway Retry Tests\n")

    await test_retry_success()

    print()

    await test_retry_exhaustion_fallback()

    print()

    await test_non_retryable_error()

    print()

    await test_deadline_during_retries()

    print("\nAll 4 retry tests passed!")


if __name__ == "__main__":
    asyncio.run(main())