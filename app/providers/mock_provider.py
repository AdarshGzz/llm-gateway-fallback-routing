from app.providers.base import BaseLLMProvider
from app.models.schemas import ChatRequest, ChatResponse, TokenUsage

class MockLLMProvider(BaseLLMProvider):
    async def generate(self, request:ChatRequest)->ChatResponse:
        return ChatResponse(
            provider = "mock",
            model = request.model,
            content = "Hello! This response came from MockLLMProvider.",
            usage = TokenUsage(
                input_tokens=0,
                output_tokens=0,
                total_tokens=0
            )
        )