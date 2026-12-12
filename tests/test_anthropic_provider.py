import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.providers.anthropic_provider import AnthropicProvider
from app.models.schemas import ChatRequest, ChatMessage


async def test_anthropic_provider():

    provider = AnthropicProvider.__new__(AnthropicProvider)
    provider.client = MagicMock()

    mock_response = MagicMock()

    mock_response.model = "claude-test-model"

    mock_response.content = [
        MagicMock(
            type="text",
            text="Hello from mocked Anthropic!"
        )
    ]

    mock_response.usage.input_tokens = 15
    mock_response.usage.output_tokens = 25

    provider.client.messages.create = AsyncMock(
        return_value=mock_response
    )

    request = ChatRequest(
        model="claude-test-model",
        messages=[
            ChatMessage(
                role="system",
                content="You are a helpful assistant."
            ),
            ChatMessage(
                role="user",
                content="Hello"
            )
        ]
    )

    response = await provider.generate(request)

    print(response.model_dump())

    provider.client.messages.create.assert_awaited_once()

    # Verify that system instructions were separated correctly
    call_kwargs = provider.client.messages.create.call_args.kwargs

    assert call_kwargs["system"] == "You are a helpful assistant."

    assert call_kwargs["messages"] == [
        {
            "role": "user",
            "content": "Hello"
        }
    ]

    assert response.provider == "anthropic"
    assert response.usage.total_tokens == 40


if __name__ == "__main__":
    asyncio.run(test_anthropic_provider())