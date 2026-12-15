import asyncio

from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.api import chat
from app.services.llm_service import LLMService


async def slow_generate(request):
    await asyncio.sleep(5)


def test_gateway_http_timeout():

    primary = MagicMock()
    primary.generate = AsyncMock(side_effect=slow_generate)

    router = MagicMock()
    
    router.resolve.return_value = [
        ("primary", primary, "primary-model")
    ]

    service = LLMService(router)
    service.gateway_timeout = 0.2

    original_service = chat.llm_service

    chat.llm_service = service

    try:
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
                    ]
                }
            )

        assert response.status_code == 504
        assert response.json() == {
            "detail": "Gateway request deadline exceeded"
        }

        assert "x-request-id" in response.headers

        print("HTTP 504 Gateway Timeout: PASS")
        print("Request ID:", response.headers["x-request-id"])

    finally:
        chat.llm_service = original_service


if __name__ == "__main__":
    test_gateway_http_timeout()