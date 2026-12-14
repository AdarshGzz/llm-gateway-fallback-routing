import asyncio
import time

from app.core.circuit_breaker import CircuitBreaker


async def test_concurrent_recovery():

    cb = CircuitBreaker(
        failure_threshold=2,
        recovery_timeout=30
    )

    # Open the circuit
    cb.record_failure()
    cb.record_failure()

    # Simulate recovery timeout
    cb.opened_at = time.monotonic() - 31

    # Simulate 10 concurrent requests
    results = await asyncio.gather(
        *[
            cb.acquire_permission()
            for _ in range(10)
        ]
    )

    allowed = results.count(True)
    blocked = results.count(False)

    assert allowed == 1
    assert blocked == 9
    assert cb.state.value == "half_open"

    print("Concurrent recovery test: PASS")
    print("Allowed recovery probes:", allowed)
    print("Blocked requests:", blocked)
    print("Circuit state:", cb.state.value)


if __name__ == "__main__":
    asyncio.run(test_concurrent_recovery())