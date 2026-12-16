import asyncio

from app.core.redis_client import create_redis_client
from app.services.rate_limiter import RateLimiter
from app.models.team_schemas import Team

from unittest.mock import AsyncMock, MagicMock
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.exceptions import RateLimiterUnavailableError


async def test_token_consumption():

    redis_client = create_redis_client()

    try:
        limiter = RateLimiter(redis_client)

        team = Team(
            team_id="test_alpha",
            name="Test Alpha",
            rate_limit=20
        )

        # Ensure the test starts with an empty bucket
        await redis_client.delete("rate_limit:test_alpha")

        allowed, remaining = await limiter.allow_request(team)

        assert allowed is True
        assert remaining == 19

        print("Test 1: Token consumption: PASS")
        print("Remaining tokens:", remaining)

    finally:
        await redis_client.delete("rate_limit:test_alpha")
        await redis_client.aclose()
        
        
async def test_bucket_exhaustion():

    redis_client = create_redis_client()

    test_key = "rate_limit:test_exhaustion"

    try:
        limiter = RateLimiter(redis_client)

        team = Team(
            team_id="test_exhaustion",
            name="Test Exhaustion",
            rate_limit=20
        )

        await redis_client.delete(test_key)

        results = []

        for _ in range(21):
            allowed, remaining = await limiter.allow_request(team)
            results.append(allowed)

        assert all(results[:20])
        assert results[20] is False

        print("Test 2: Bucket exhaustion: PASS")
        print("Allowed requests:", sum(results))
        print("Rejected requests:", results.count(False))

    finally:
        await redis_client.delete(test_key)
        await redis_client.aclose()
        

async def test_token_refill():

    redis_client = create_redis_client()
    test_key = "rate_limit:test_refill"

    try:
        limiter = RateLimiter(redis_client)

        team = Team(
            team_id="test_refill",
            name="Test Refill",
            rate_limit=20
        )

        await redis_client.delete(test_key)

        # Exhaust the bucket
        for _ in range(20):
            allowed, _ = await limiter.allow_request(team)
            assert allowed is True

        # Bucket should now be empty
        allowed, _ = await limiter.allow_request(team)
        assert allowed is False

        # Wait for approximately one token to refill
        await asyncio.sleep(3.2)

        # One request should now be allowed
        allowed, remaining = await limiter.allow_request(team)

        assert allowed is True

        print("Test 3: Continuous token refill: PASS")
        print("Remaining whole tokens:", remaining)

    finally:
        await redis_client.delete(test_key)
        await redis_client.aclose()
        
async def test_team_isolation():

    redis_client = create_redis_client()

    alpha_key = "rate_limit:test_isolation_alpha"
    beta_key = "rate_limit:test_isolation_beta"

    try:
        limiter = RateLimiter(redis_client)

        alpha = Team(
            team_id="test_isolation_alpha",
            name="Test Alpha",
            rate_limit=20
        )

        beta = Team(
            team_id="test_isolation_beta",
            name="Test Beta",
            rate_limit=50
        )

        await redis_client.delete(alpha_key, beta_key)

        # Exhaust Team Alpha's bucket
        for _ in range(20):
            allowed, _ = await limiter.allow_request(alpha)
            assert allowed is True

        # Team Alpha should now be rejected
        alpha_allowed, _ = await limiter.allow_request(alpha)

        assert alpha_allowed is False

        # Team Beta should remain unaffected
        beta_allowed, beta_remaining = await limiter.allow_request(beta)

        assert beta_allowed is True
        assert beta_remaining == 49

        print("Test 4: Team isolation: PASS")
        print("Team Alpha rejected:", not alpha_allowed)
        print("Team Beta allowed:", beta_allowed)

    finally:
        await redis_client.delete(alpha_key, beta_key)
        await redis_client.aclose()
        
async def test_concurrent_requests():

    redis_client = create_redis_client()
    test_key = "rate_limit:test_concurrent"

    try:
        limiter = RateLimiter(redis_client)

        team = Team(
            team_id="test_concurrent",
            name="Test Concurrent",
            rate_limit=10
        )

        await redis_client.delete(test_key)

        # Send 50 concurrent requests
        results = await asyncio.gather(
            *[
                limiter.allow_request(team)
                for _ in range(50)
            ]
        )

        allowed_count = sum(
            1 for allowed, _ in results if allowed
        )

        rejected_count = sum(
            1 for allowed, _ in results if not allowed
        )

        assert allowed_count == 10, (
            f"Expected 10 allowed, got {allowed_count}"
        )

        assert rejected_count == 40, (
            f"Expected 40 rejected, got {rejected_count}"
        )

        print("Test 5: Concurrent request safety: PASS")
        print("Allowed requests:", allowed_count)
        print("Rejected requests:", rejected_count)

    finally:
        await redis_client.delete(test_key)
        await redis_client.aclose()
        
        
        
async def test_redis_failure():

    redis_client = MagicMock()

    redis_client.eval = AsyncMock(
        side_effect=RedisConnectionError(
            "Simulated Redis outage"
        )
    )

    limiter = RateLimiter(redis_client)

    team = Team(
        team_id="test_redis_failure",
        name="Test Redis Failure",
        rate_limit=20
    )

    try:
        await limiter.allow_request(team)

    except RateLimiterUnavailableError:
        print("Test 6: Redis failure handled safely: PASS")

    else:
        raise AssertionError(
            "Expected RateLimiterUnavailableError"
        )


async def main():
    await test_token_consumption()
    await test_bucket_exhaustion()
    await test_token_refill()
    await test_team_isolation()
    await test_concurrent_requests()
    await test_redis_failure()

    print("\nAll 6 rate limiter tests passed!")


if __name__ == "__main__":
    asyncio.run(main())