import asyncio
import time

from unittest.mock import AsyncMock, MagicMock

from app.services.llm_service import LLMService
from app.models.schemas import ChatRequest, ChatMessage

from app.core.exceptions import ProviderTimeoutError


async def test_gateway_deadline():

    # Simulate a slow provider
    async def slow_provider(request):
        await asyncio.sleep(5)

    primary = MagicMock()
    primary.generate = AsyncMock(side_effect=slow_provider)

    fallback = MagicMock()
    fallback.generate = AsyncMock()

    # Mock provider routing
    router = MagicMock()

    router.resolve.return_value = [
        ("primary", primary, "primary-model"),
        ("fallback", fallback, "fallback-model")
    ]

    service = LLMService(router)

    # Override timeout for this test only
    service.gateway_timeout = 0.2

    request = ChatRequest(
        model="general-chat",
        messages=[
            ChatMessage(
                role="user",
                content="Test gateway deadline"
            )
        ]
    )

    start_time = time.perf_counter()

    try:
        await service.generate(
            request,
            request_id="deadline-test-001"
        )

    except ProviderTimeoutError as error:

        elapsed = time.perf_counter() - start_time

        assert elapsed < 1.0, (
            f"Gateway exceeded expected deadline: {elapsed:.2f}s"
        )

        primary.generate.assert_awaited_once()
        fallback.generate.assert_not_awaited()

        assert str(error) == "Gateway request deadline exceeded"

        print(
            f"Gateway deadline enforced in {elapsed:.3f} seconds: PASS"
        )

    else:
        raise AssertionError(
            "Expected ProviderTimeoutError was not raised"
        )


if __name__ == "__main__":
    asyncio.run(test_gateway_deadline())