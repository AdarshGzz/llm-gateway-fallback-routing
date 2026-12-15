import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

from app.services.llm_service import LLMService
from app.core.circuit_registry import CircuitBreakerRegistry
from app.core.circuit_breaker import CircuitState

from app.core.exceptions import (
    ProviderConnectionError,
    ProviderTimeoutError
)

from app.models.schemas import (
    ChatRequest,
    ChatMessage,
    ChatResponse,
    TokenUsage
)


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def create_request(content="Test circuit breaker"):

    return ChatRequest(
        model="general-chat",
        messages=[
            ChatMessage(
                role="user",
                content=content
            )
        ]
    )


def create_response(
    provider_name="mock",
    content="Fallback successful"
):

    return ChatResponse(
        provider=provider_name,
        model="test-model",
        content=content,
        usage=TokenUsage(
            input_tokens=0,
            output_tokens=0,
            total_tokens=0
        )
    )


def create_service(primary, fallback, threshold=5):

    router = MagicMock()

    router.resolve.return_value = [
        ("primary", primary, "primary-model"),
        ("fallback", fallback, "fallback-model")
    ]

    registry = CircuitBreakerRegistry()

    service = LLMService(
        router,
        circuit_registry=registry
    )

    # Disable retries to isolate circuit breaker behavior
    service.max_retries = 0

    breaker = registry.get_breaker("primary")
    breaker.failure_threshold = threshold

    return service, breaker


async def open_circuit(service, breaker, request):

    for _ in range(breaker.failure_threshold):

        response = await service.generate(request)

        assert response.provider == "mock"

    assert breaker.state == CircuitState.OPEN


def expire_recovery_timeout(breaker):

    breaker.opened_at = (
        time.monotonic()
        - breaker.recovery_timeout
        - 1
    )


# --------------------------------------------------
# Tests 1, 2, 3: Circuit opening and fallback
# --------------------------------------------------

async def test_circuit_opening_and_fallback():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=ProviderConnectionError(
            "Simulated primary outage"
        )
    )

    fallback = MagicMock()

    fallback.generate = AsyncMock(
        return_value=create_response()
    )

    service, breaker = create_service(
        primary,
        fallback,
        threshold=5
    )

    request = create_request()

    await open_circuit(service, breaker, request)

    assert breaker.failure_count == 5
    assert primary.generate.await_count == 5

    print("Test 1: Circuit opened after five failures: PASS")

    # Sixth request should skip primary
    response = await service.generate(request)

    assert response.provider == "mock"
    assert primary.generate.await_count == 5

    print("Test 2: OPEN circuit skips primary: PASS")

    assert fallback.generate.await_count == 6

    print("Test 3: Fallback succeeds while circuit OPEN: PASS")


# --------------------------------------------------
# Test 4: Successful HALF_OPEN recovery
# --------------------------------------------------

async def test_successful_recovery():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=ProviderConnectionError(
            "Primary unavailable"
        )
    )

    fallback = MagicMock()

    fallback.generate = AsyncMock(
        return_value=create_response()
    )

    service, breaker = create_service(
        primary,
        fallback,
        threshold=2
    )

    request = create_request("Test successful recovery")

    await open_circuit(service, breaker, request)

    expire_recovery_timeout(breaker)

    # Simulate recovered primary provider
    primary.generate = AsyncMock(
        return_value=create_response(
            provider_name="primary",
            content="Provider recovered"
        )
    )

    response = await service.generate(request)

    assert response.provider == "primary"
    assert breaker.state == CircuitState.CLOSED
    assert breaker.failure_count == 0
    assert breaker.probe_in_progress is False
    assert breaker.active_probe_id is None

    print("Test 4: HALF_OPEN recovery succeeds: PASS")


# --------------------------------------------------
# Tests 5, 6: Failed recovery and provider skipping
# --------------------------------------------------

async def test_failed_recovery():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=ProviderConnectionError(
            "Primary provider still unavailable"
        )
    )

    fallback = MagicMock()

    fallback.generate = AsyncMock(
        return_value=create_response()
    )

    service, breaker = create_service(
        primary,
        fallback,
        threshold=2
    )

    request = create_request("Test failed recovery")

    await open_circuit(service, breaker, request)

    expire_recovery_timeout(breaker)

    previous_generation = breaker.generation

    # HALF_OPEN probe fails
    response = await service.generate(request)

    assert response.provider == "mock"
    assert breaker.state == CircuitState.OPEN
    assert breaker.generation == previous_generation + 1
    assert breaker.failure_count == 2
    assert breaker.probe_in_progress is False
    assert breaker.active_probe_id is None

    print("Test 5: Failed HALF_OPEN recovery reopens circuit: PASS")

    # Subsequent request must skip primary
    previous_calls = primary.generate.await_count

    response = await service.generate(request)

    assert response.provider == "mock"
    assert primary.generate.await_count == previous_calls

    print("Test 6: Primary skipped after failed recovery: PASS")


# --------------------------------------------------
# Test 7: Gateway deadline cancels recovery probe
# --------------------------------------------------

async def test_gateway_deadline_cancels_probe():

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=ProviderConnectionError(
            "Primary unavailable"
        )
    )

    fallback = MagicMock()

    fallback.generate = AsyncMock(
        return_value=create_response()
    )

    service, breaker = create_service(
        primary,
        fallback,
        threshold=2
    )

    request = create_request(
        "Test gateway deadline during recovery"
    )

    # Open the circuit
    await open_circuit(service, breaker, request)

    expire_recovery_timeout(breaker)

    previous_generation = breaker.generation

    # Simulate slow recovery probe
    async def slow_provider(request):
        await asyncio.sleep(5)
        return create_response(
            provider_name="primary",
            content="Late response"
        )

    primary.generate = AsyncMock(
        side_effect=slow_provider
    )

    # Short deadline for testing
    service.gateway_timeout = 0.2

    start_time = time.perf_counter()

    try:
        await service.generate(
            request,
            request_id="circuit-deadline-test"
        )

    except ProviderTimeoutError as error:

        elapsed = time.perf_counter() - start_time

        assert str(error) == (
            "Gateway request deadline exceeded"
        )

        assert elapsed < 1.0

        # Cancellation must reopen the circuit
        assert breaker.state == CircuitState.OPEN

        # Recovery probe must be released
        assert breaker.probe_in_progress is False
        assert breaker.active_probe_id is None

        # Generation must advance
        assert breaker.generation == previous_generation + 1

        # Fallback must not run after gateway deadline
        assert fallback.generate.await_count == 2

        # New requests must be blocked
        admission = await breaker.acquire_permission()
        assert admission is None

        print(
            "Test 7: Gateway deadline cancels recovery probe: PASS"
        )

        print(
            f"Cancellation completed in {elapsed:.3f} seconds"
        )

    else:
        raise AssertionError(
            "Expected ProviderTimeoutError"
        )


# --------------------------------------------------
# Run complete integration suite
# --------------------------------------------------

async def main():

    print("\nStarting Circuit Integration Tests\n")

    await test_circuit_opening_and_fallback()

    print()

    await test_successful_recovery()

    print()

    await test_failed_recovery()

    print()

    await test_gateway_deadline_cancels_probe()

    print("\nAll 7 circuit integration scenarios passed!")


if __name__ == "__main__":
    asyncio.run(main())