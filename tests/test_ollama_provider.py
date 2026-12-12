import asyncio
import json
import httpx

from app.providers.ollama_provider import OllamaProvider
from app.models.schemas import ChatRequest, ChatMessage


def mock_handler(request: httpx.Request) -> httpx.Response:

    assert request.method == "POST"
    assert request.url.path == "/api/chat"

    payload = json.loads(request.content)

    assert payload["model"] == "llama3.2"
    assert payload["stream"] is False
    assert payload["messages"] == [
        {
            "role": "user",
            "content": "Hello"
        }
    ]

    return httpx.Response(
        status_code=200,
        json={
            "model": "llama3.2",
            "message": {
                "role": "assistant",
                "content": "Hello from mocked Ollama!"
            },
            "prompt_eval_count": 12,
            "eval_count": 18
        }
    )


async def test_ollama_provider():

    provider = OllamaProvider()

    await provider.client.aclose()

    provider.client = httpx.AsyncClient(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(mock_handler)
    )

    try:
        request = ChatRequest(
            model="llama3.2",
            messages=[
                ChatMessage(
                    role="user",
                    content="Hello"
                )
            ]
        )

        response = await provider.generate(request)

        print(response.model_dump())

        assert response.provider == "ollama"
        assert response.content == "Hello from mocked Ollama!"
        assert response.usage.input_tokens == 12
        assert response.usage.output_tokens == 18
        assert response.usage.total_tokens == 30

    finally:
        await provider.client.aclose()


if __name__ == "__main__":
    asyncio.run(test_ollama_provider())