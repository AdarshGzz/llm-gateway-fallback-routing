import asyncio
import math
import time
import uuid

from app.core.circuit_breaker import (
    CircuitBreaker,
    CircuitAdmission,
    CircuitState
)


def create_breaker():
    return CircuitBreaker(
        failure_threshold=2,
        recovery_timeout=30
    )


async def open_circuit(cb):
    for _ in range(cb.failure_threshold):
        admission = await cb.acquire_permission()
        assert admission is not None
        await cb.complete_failure(admission)


def expire_recovery_timeout(cb):
    cb.opened_at = time.monotonic() - cb.recovery_timeout - 1


def test_initialization():
    cb = create_breaker()

    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0
    assert cb.generation == 0
    assert cb.opened_at is None
    assert cb.probe_in_progress is False
    assert cb.active_probe_id is None
    assert not cb.lock.locked()

    print("Test 1: Circuit initialization: PASS")


def test_invalid_configuration():

    invalid_cases = [
        {"failure_threshold": 0},
        {"failure_threshold": -1},
        {"recovery_timeout": 0},
        {"recovery_timeout": -5},
        {"recovery_timeout": math.inf},
        {"recovery_timeout": math.nan},
    ]

    for config in invalid_cases:
        try:
            CircuitBreaker(**config)
        except ValueError:
            pass
        else:
            raise AssertionError(
                f"Expected ValueError for {config}"
            )

    print("Test 2: Invalid configuration rejected: PASS")


async def test_circuit_opening():
    cb = create_breaker()

    first = await cb.acquire_permission()
    await cb.complete_failure(first)

    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 1

    second = await cb.acquire_permission()
    await cb.complete_failure(second)

    assert cb.state == CircuitState.OPEN
    assert cb.failure_count == 2
    assert cb.generation == 1
    assert cb.opened_at is not None

    print("Test 3: CLOSED -> OPEN: PASS")


async def test_success_reset():
    cb = create_breaker()

    first = await cb.acquire_permission()
    await cb.complete_failure(first)

    second = await cb.acquire_permission()
    await cb.complete_success(second)

    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0
    assert cb.opened_at is None

    print("Test 4: Success resets failures: PASS")


async def test_open_blocking():
    cb = create_breaker()

    await open_circuit(cb)

    assert cb.state == CircuitState.OPEN
    assert await cb.acquire_permission() is None

    print("Test 5: OPEN blocks requests: PASS")


async def test_half_open_transition():
    cb = create_breaker()

    await open_circuit(cb)
    expire_recovery_timeout(cb)

    admission = await cb.acquire_permission()

    assert admission is not None
    assert admission.is_probe is True
    assert cb.state == CircuitState.HALF_OPEN
    assert cb.probe_in_progress is True

    print("Test 6: OPEN -> HALF_OPEN: PASS")


async def test_concurrent_recovery():
    cb = create_breaker()

    await open_circuit(cb)
    expire_recovery_timeout(cb)

    results = await asyncio.gather(
        *[
            cb.acquire_permission()
            for _ in range(10)
        ]
    )

    allowed = [a for a in results if a is not None]

    assert len(allowed) == 1
    assert results.count(None) == 9
    assert allowed[0].is_probe is True
    assert cb.state == CircuitState.HALF_OPEN

    print("Test 7: Single concurrent recovery probe: PASS")


async def test_unauthorized_completion():
    cb = create_breaker()

    await open_circuit(cb)
    expire_recovery_timeout(cb)

    probe = await cb.acquire_permission()

    unauthorized = CircuitAdmission(
        generation=probe.generation,
        request_id=str(uuid.uuid4()),
        is_probe=True
    )

    await cb.complete_success(unauthorized)

    assert cb.state == CircuitState.HALF_OPEN
    assert cb.active_probe_id == probe.request_id

    print("Test 8: Unauthorized completion rejected: PASS")


async def test_successful_recovery():
    cb = create_breaker()

    await open_circuit(cb)
    expire_recovery_timeout(cb)

    probe = await cb.acquire_permission()

    await cb.complete_success(probe)

    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0
    assert cb.probe_in_progress is False
    assert cb.active_probe_id is None

    print("Test 9: Successful recovery: PASS")


async def test_failed_recovery():
    cb = create_breaker()

    await open_circuit(cb)
    expire_recovery_timeout(cb)

    probe = await cb.acquire_permission()
    previous_generation = cb.generation

    await cb.complete_failure(probe)

    assert cb.state == CircuitState.OPEN
    assert cb.generation == previous_generation + 1
    assert cb.failure_count == cb.failure_threshold
    assert cb.probe_in_progress is False
    assert cb.active_probe_id is None
    assert await cb.acquire_permission() is None

    print("Test 10: Failed recovery reopens circuit: PASS")


async def test_stale_success():
    cb = create_breaker()

    admissions = await asyncio.gather(
        *[
            cb.acquire_permission()
            for _ in range(3)
        ]
    )

    await cb.complete_failure(admissions[0])
    await cb.complete_failure(admissions[1])

    assert cb.state == CircuitState.OPEN

    await cb.complete_success(admissions[2])

    assert cb.state == CircuitState.OPEN
    assert cb.failure_count == 2

    print("Test 11: Stale success ignored: PASS")


async def test_stale_failure():
    cb = create_breaker()

    admissions = await asyncio.gather(
        *[
            cb.acquire_permission()
            for _ in range(3)
        ]
    )

    await cb.complete_failure(admissions[0])
    await cb.complete_failure(admissions[1])

    generation = cb.generation

    await cb.complete_failure(admissions[2])

    assert cb.state == CircuitState.OPEN
    assert cb.generation == generation
    assert cb.failure_count == 2

    print("Test 12: Stale failure ignored: PASS")


async def test_probe_cancellation():
    cb = create_breaker()

    await open_circuit(cb)
    expire_recovery_timeout(cb)

    async def recovery_probe():
        admission = await cb.acquire_permission()

        assert admission is not None
        assert admission.is_probe is True

        try:
            await asyncio.sleep(5)

        except asyncio.CancelledError:
            await cb.cancel_probe(admission)
            raise

    task = asyncio.create_task(recovery_probe())

    await asyncio.sleep(0.05)

    assert cb.state == CircuitState.HALF_OPEN

    previous_generation = cb.generation

    task.cancel()

    try:
        await task
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError(
            "Expected recovery probe cancellation"
        )

    assert cb.state == CircuitState.OPEN
    assert cb.generation == previous_generation + 1
    assert cb.probe_in_progress is False
    assert cb.active_probe_id is None
    assert await cb.acquire_permission() is None

    print("Test 13: Recovery probe cancellation: PASS")


async def test_unauthorized_cancellation():
    cb = create_breaker()

    await open_circuit(cb)
    expire_recovery_timeout(cb)

    probe = await cb.acquire_permission()

    unauthorized = CircuitAdmission(
        generation=probe.generation,
        request_id=str(uuid.uuid4()),
        is_probe=True
    )

    await cb.cancel_probe(unauthorized)

    assert cb.state == CircuitState.HALF_OPEN
    assert cb.active_probe_id == probe.request_id

    await cb.complete_success(probe)

    assert cb.state == CircuitState.CLOSED

    print("Test 14: Unauthorized cancellation rejected: PASS")


async def test_concurrent_failures():
    cb = create_breaker()

    admissions = await asyncio.gather(
        *[
            cb.acquire_permission()
            for _ in range(3)
        ]
    )

    await asyncio.gather(
        *[
            cb.complete_failure(admission)
            for admission in admissions
        ]
    )

    assert cb.state == CircuitState.OPEN
    assert cb.failure_count == 2
    assert cb.generation == 1

    print("Test 15: Concurrent failure updates: PASS")


async def test_unique_admissions():
    cb = create_breaker()

    admissions = await asyncio.gather(
        *[
            cb.acquire_permission()
            for _ in range(10)
        ]
    )

    assert all(a is not None for a in admissions)
    assert all(a.generation == 0 for a in admissions)
    assert all(a.is_probe is False for a in admissions)

    ids = {a.request_id for a in admissions}

    assert len(ids) == 10

    print("Test 16: Unique admission tokens: PASS")


async def main():

    print("\nStarting Circuit Breaker Test Suite\n")

    test_initialization()
    test_invalid_configuration()

    tests = [
        test_circuit_opening,
        test_success_reset,
        test_open_blocking,
        test_half_open_transition,
        test_concurrent_recovery,
        test_unauthorized_completion,
        test_successful_recovery,
        test_failed_recovery,
        test_stale_success,
        test_stale_failure,
        test_probe_cancellation,
        test_unauthorized_cancellation,
        test_concurrent_failures,
        test_unique_admissions
    ]

    for test in tests:
        await test()

    print("\nAll 16 circuit breaker tests passed!")


if __name__ == "__main__":
    asyncio.run(main())