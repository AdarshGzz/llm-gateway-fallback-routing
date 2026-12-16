from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.main import app
from app.api import chat

from app.core.auth import get_authenticated_team
from app.core.rate_limit_dependency import rate_limiter
from app.core.exceptions import RateLimiterUnavailableError

from app.models.team_schemas import Team


TEST_TEAM = Team(
    team_id="test_alpha",
    name="Test Alpha",
    rate_limit=20
)


def test_http_429():

    # Save original methods
    original_method = rate_limiter.allow_request
    original_generate = chat.llm_service.generate

    # Simulate exhausted token bucket
    rate_limiter.allow_request = AsyncMock(
        return_value=(False, 0)
    )

    # Mock LLM execution
    chat.llm_service.generate = AsyncMock()

    # Bypass authentication with a test team
    app.dependency_overrides[get_authenticated_team] = (
        lambda: TEST_TEAM
    )

    try:
        with TestClient(app) as client:

            response = client.post(
                "/v1/chat/completions",
                json={
                    "model": "general-chat",
                    "messages": [
                        {
                            "role": "user",
                            "content": "Test HTTP 429"
                        }
                    ]
                }
            )

        # Verify HTTP response
        assert response.status_code == 429

        assert response.json() == {
            "detail": "Team rate limit exceeded"
        }

        assert "x-request-id" in response.headers

        # Rejected request must never reach LLMService
        chat.llm_service.generate.assert_not_awaited()

        # Rate limiter should execute once
        rate_limiter.allow_request.assert_awaited_once()

        print("Test 1: HTTP 429 rate limit exceeded: PASS")
        print("LLMService not executed: PASS")

    finally:
        # Restore original methods
        rate_limiter.allow_request = original_method
        chat.llm_service.generate = original_generate

        # Remove test dependency overrides
        app.dependency_overrides.pop(
            get_authenticated_team,
            None
        )


def test_http_503():

    # Save original methods
    original_method = rate_limiter.allow_request
    original_generate = chat.llm_service.generate

    # Simulate Redis connection failure
    rate_limiter.allow_request = AsyncMock(
        side_effect=RateLimiterUnavailableError(
            "Simulated Redis outage"
        )
    )

    # Mock LLM execution
    chat.llm_service.generate = AsyncMock()

    # Bypass authentication with a test team
    app.dependency_overrides[get_authenticated_team] = (
        lambda: TEST_TEAM
    )

    try:
        with TestClient(app) as client:

            response = client.post(
                "/v1/chat/completions",
                json={
                    "model": "general-chat",
                    "messages": [
                        {
                            "role": "user",
                            "content": "Test HTTP 503"
                        }
                    ]
                }
            )

        # Verify HTTP response
        assert response.status_code == 503

        assert response.json() == {
            "detail": "Rate limiting service unavailable"
        }

        assert "x-request-id" in response.headers

        # Redis failure must prevent LLM execution
        chat.llm_service.generate.assert_not_awaited()

        # Rate limiter should execute once
        rate_limiter.allow_request.assert_awaited_once()

        print("Test 2: HTTP 503 Redis unavailable: PASS")
        print("LLMService not executed: PASS")

    finally:
        # Restore original methods
        rate_limiter.allow_request = original_method
        chat.llm_service.generate = original_generate

        # Remove test dependency overrides
        app.dependency_overrides.pop(
            get_authenticated_team,
            None
        )


def main():

    print("\nStarting Rate Limit HTTP Tests\n")

    test_http_429()

    print()

    test_http_503()

    print("\nAll 2 rate limit HTTP tests passed!")


if __name__ == "__main__":
    main()