import asyncio
import time

from app.core.circuit_breaker import CircuitBreaker


async def test_concurrent_recovery():

    cb = CircuitBreaker(
        failure_threshold=2,
        recovery_timeout=30
    )

    # --------------------------------------------------
    # Step 1: Open the circuit
    # --------------------------------------------------

    for _ in range(2):

        admission = await cb.acquire_permission()

        assert admission is not None

        await cb.complete_failure(admission)

    assert cb.state.value == "open"

    print("Test 1: Circuit opened after two failures: PASS")

    # --------------------------------------------------
    # Step 2: Simulate recovery timeout
    # --------------------------------------------------

    cb.opened_at = time.monotonic() - 31

    # --------------------------------------------------
    # Step 3: Simulate 10 concurrent requests
    # --------------------------------------------------

    results = await asyncio.gather(
        *[
            cb.acquire_permission()
            for _ in range(10)
        ]
    )

    # Admission tokens represent allowed requests.
    # None represents a blocked request.

    allowed_admissions = [
        admission
        for admission in results
        if admission is not None
    ]

    blocked_requests = sum(
        admission is None
        for admission in results
    )

    allowed = len(allowed_admissions)

    # --------------------------------------------------
    # Step 4: Verify single recovery probe
    # --------------------------------------------------

    assert allowed == 1, (
        f"Expected 1 recovery probe, got {allowed}"
    )

    assert blocked_requests == 9, (
        f"Expected 9 blocked requests, got {blocked_requests}"
    )

    assert cb.state.value == "half_open"

    print("Test 2: Single concurrent recovery probe: PASS")
    print("Allowed recovery probes:", allowed)
    print("Blocked requests:", blocked_requests)
    print("Circuit state:", cb.state.value)

    # --------------------------------------------------
    # Step 5: Complete the recovery probe
    # --------------------------------------------------

    recovery_admission = allowed_admissions[0]

    await cb.complete_success(recovery_admission)

    assert cb.state.value == "closed"

    print("Test 3: Successful recovery closes circuit: PASS")

    print("\nAll 3 circuit concurrency checks passed!")


if __name__ == "__main__":
    asyncio.run(test_concurrent_recovery())