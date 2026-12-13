import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.services.llm_service import LLMService
from app.models.schemas import ChatRequest, ChatMessage, ChatResponse, TokenUsage

from app.core.exceptions import (
    ProviderTimeoutError,
    ProviderConnectionError,
    ProviderUnavailableError,
    ProviderInvalidRequestError
)


def create_request():
    return ChatRequest(
        model="general-chat",
        messages=[
            ChatMessage(role="user", content="Hello")
        ]
    )


def create_response(provider_name):
    return ChatResponse(
        provider=provider_name,
        model="test-model",
        content=f"Response from {provider_name}",
        usage=TokenUsage(
            input_tokens=10,
            output_tokens=20,
            total_tokens=30
        )
    )


def create_service(primary, fallback):
    router = MagicMock()

    router.resolve.return_value = [
        (primary, "primary-model"),
        (fallback, "fallback-model")
    ]

    return LLMService(router)


async def test_primary_failure():

    primary = MagicMock()
    primary.generate = AsyncMock(
        side_effect=ProviderTimeoutError("Primary timed out")
    )

    fallback = MagicMock()
    fallback.generate = AsyncMock(
        return_value=create_response("fallback")
    )

    service = create_service(primary, fallback)

    response = await service.generate(create_request())

    assert response.provider == "fallback"
    primary.generate.assert_awaited_once()
    fallback.generate.assert_awaited_once()

    print("Test 1: Primary failure -> Fallback success: PASS")


async def test_primary_success():

    primary = MagicMock()
    primary.generate = AsyncMock(
        return_value=create_response("primary")
    )

    fallback = MagicMock()
    fallback.generate = AsyncMock()

    service = create_service(primary, fallback)

    response = await service.generate(create_request())

    assert response.provider == "primary"
    primary.generate.assert_awaited_once()
    fallback.generate.assert_not_awaited()

    print("Test 2: Primary success -> No fallback: PASS")


async def test_all_providers_fail():

    primary = MagicMock()
    primary.generate = AsyncMock(
        side_effect=ProviderTimeoutError("Primary timeout")
    )

    fallback = MagicMock()
    fallback.generate = AsyncMock(
        side_effect=ProviderConnectionError("Fallback unavailable")
    )

    service = create_service(primary, fallback)

    try:
        await service.generate(create_request())

    except ProviderUnavailableError:
        primary.generate.assert_awaited_once()
        fallback.generate.assert_awaited_once()

        print("Test 3: All providers failed: PASS")

    else:
        raise AssertionError(
            "Expected ProviderUnavailableError"
        )


async def test_non_retryable_error():

    primary = MagicMock()
    primary.generate = AsyncMock(
        side_effect=ProviderInvalidRequestError("Invalid request")
    )

    fallback = MagicMock()
    fallback.generate = AsyncMock()

    service = create_service(primary, fallback)

    try:
        await service.generate(create_request())

    except ProviderInvalidRequestError:
        fallback.generate.assert_not_awaited()

        print("Test 4: Non-retryable error stops fallback: PASS")

    else:
        raise AssertionError(
            "Expected ProviderInvalidRequestError"
        )


async def main():

    await test_primary_failure()
    await test_primary_success()
    await test_all_providers_fail()
    await test_non_retryable_error()

    print("\nAll fallback routing tests passed!")


if __name__ == "__main__":
    asyncio.run(main())