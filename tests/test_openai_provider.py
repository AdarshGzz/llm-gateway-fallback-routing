import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.providers.openai_provider import OpenAIProvider
from app.models.schemas import ChatRequest, ChatMessage


async def test_openai_provider():

    provider = OpenAIProvider.__new__(OpenAIProvider)

    provider.client = MagicMock()

    mock_response = MagicMock()

    mock_response.model = "gpt-4o-mini"
    mock_response.choices = [
        MagicMock(
            message=MagicMock(
                content="Hello from mocked OpenAI!"
            )
        )
    ]

    mock_response.usage.prompt_tokens = 10
    mock_response.usage.completion_tokens = 20
    mock_response.usage.total_tokens = 30

    provider.client.chat.completions.create = AsyncMock(
        return_value=mock_response
    )

    request = ChatRequest(
        model="gpt-4o-mini",
        messages=[
            ChatMessage(
                role="user",
                content="Hello"
            )
        ]
    )

    response = await provider.generate(request)

    print(response.model_dump())

    provider.client.chat.completions.create.assert_awaited_once()


if __name__ == "__main__":
    asyncio.run(test_openai_provider())