import asyncio

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.api import chat

from app.services.llm_service import LLMService

from app.core.rate_limit_dependency import enforce_rate_limit

from app.models.team_schemas import Team


TEST_TEAM = Team(
    team_id="test_timeout_team",
    name="Timeout Test Team",
    rate_limit=100
)


async def slow_generate(request):

    await asyncio.sleep(5)


def test_gateway_http_timeout():

    # --------------------------------------------------
    # Configure slow provider
    # --------------------------------------------------

    primary = MagicMock()

    primary.generate = AsyncMock(
        side_effect=slow_generate
    )

    router = MagicMock()

    router.resolve.return_value = [
        ("primary", primary, "primary-model")
    ]

    service = LLMService(router)

    service.gateway_timeout = 0.2

    original_service = chat.llm_service

    # --------------------------------------------------
    # Override authentication and rate limiting
    # --------------------------------------------------

    async def override_rate_limit():
        return TEST_TEAM

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[enforce_rate_limit] = (
        override_rate_limit
    )

    chat.llm_service = service

    try:
        # --------------------------------------------------
        # Isolate budget admission and reservation
        # --------------------------------------------------

        with patch.object(
            chat.reservation_calculator,
            "calculate",
            return_value=0
        ):

            with patch.object(
                chat.BudgetService,
                "reserve_request",
                new_callable=AsyncMock
            ):

                with TestClient(app) as client:

                    response = client.post(
                        "/v1/chat/completions",
                        json={
                            "model": "general-chat",
                            "messages": [
                                {
                                    "role": "user",
                                    "content": "Test HTTP 504"
                                }
                            ],
                            "max_tokens": 100
                        }
                    )

        # --------------------------------------------------
        # Verify HTTP timeout
        # --------------------------------------------------

        assert response.status_code == 504, (
            f"Expected 504, got "
            f"{response.status_code}: {response.text}"
        )

        assert response.json() == {
            "detail": "Gateway request deadline exceeded"
        }

        assert "x-request-id" in response.headers

        primary.generate.assert_awaited_once()

        print("HTTP 504 Gateway Timeout: PASS")

        print(
            "Request ID:",
            response.headers["x-request-id"]
        )

    finally:
        # --------------------------------------------------
        # Restore application state
        # --------------------------------------------------

        chat.llm_service = original_service

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            original_overrides
        )


if __name__ == "__main__":
    test_gateway_http_timeout()