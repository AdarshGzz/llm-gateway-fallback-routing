import asyncio
import httpx

from unittest.mock import MagicMock

from app.services.health_service import HealthService
from app.models.health_schemas import HealthStatus
from app.core.circuit_registry import CircuitBreakerRegistry


async def test_mock_health():

    service = HealthService({
        "mock": MagicMock()
    })

    result = await service.check_all()

    assert len(result.providers) == 1
    assert result.providers[0].status == HealthStatus.HEALTHY

    print("Test 1: Mock provider healthy: PASS")


async def test_ollama_healthy():

    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/api/tags"

        return httpx.Response(
            status_code=200,
            json={"models": []}
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler)
    ) as client:

        provider = MagicMock()
        provider.client = client

        service = HealthService({
            "ollama": provider
        })

        result = await service.check_all()

        assert result.providers[0].status == HealthStatus.HEALTHY

    print("Test 2: Ollama HTTP 200 healthy: PASS")


async def test_ollama_connection_failure():

    def handler(request):
        raise httpx.ConnectError(
            "Simulated connection failure"
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler)
    ) as client:

        provider = MagicMock()
        provider.client = client

        service = HealthService({
            "ollama": provider
        })

        result = await service.check_all()

        assert result.providers[0].status == HealthStatus.UNHEALTHY

    print("Test 3: Ollama connection failure: PASS")


async def test_ollama_http_error():

    def handler(request):
        return httpx.Response(
            status_code=503,
            json={"error": "Service unavailable"}
        )

    async with httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(handler)
    ) as client:

        provider = MagicMock()
        provider.client = client

        service = HealthService({
            "ollama": provider
        })

        result = await service.check_all()

        assert result.providers[0].status == HealthStatus.UNHEALTHY

    print("Test 4: Ollama HTTP 503 unhealthy: PASS")


async def test_external_provider_unknown():

    service = HealthService({
        "openai": MagicMock(),
        "anthropic": MagicMock()
    })

    result = await service.check_all()

    assert len(result.providers) == 2

    assert all(
        provider.status == HealthStatus.UNKNOWN
        for provider in result.providers
    )

    print("Test 5: OpenAI and Anthropic unknown: PASS")
    
    

async def test_health_does_not_modify_circuit():

    registry = CircuitBreakerRegistry()
    breaker = registry.get_breaker("ollama")

    initial_state = breaker.state
    initial_generation = breaker.generation
    initial_failures = breaker.failure_count

    service = HealthService({
        "ollama": MagicMock()
    })

    # Simulate an unavailable Ollama endpoint
    async def unavailable(*args, **kwargs):
        raise httpx.ConnectError("Simulated outage")

    service.providers["ollama"].client.get = unavailable

    result = await service.check_all()

    assert result.providers[0].status == HealthStatus.UNHEALTHY

    assert breaker.state == initial_state
    assert breaker.generation == initial_generation
    assert breaker.failure_count == initial_failures

    print("Test 6: Health checks do not modify circuit state: PASS")


async def main():

    print("\nStarting Provider Health Tests\n")

    await test_mock_health()
    await test_ollama_healthy()
    await test_ollama_connection_failure()
    await test_ollama_http_error()
    await test_external_provider_unknown()
    await test_health_does_not_modify_circuit()

    print("\nAll 6 provider health tests passed!")


if __name__ == "__main__":
    asyncio.run(main())