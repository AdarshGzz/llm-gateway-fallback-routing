from app.providers.base import BaseLLMProvider
from app.models.schemas import ChatRequest, ChatResponse

class LLMService:
    def __init__(self,provider:BaseLLMProvider):
        self.provider = provider

    async def generate(self, request:ChatRequest)->ChatResponse:
        return await self.provider.generate(request)