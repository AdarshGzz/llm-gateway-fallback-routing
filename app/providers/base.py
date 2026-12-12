from abc import ABC, abstractmethod
from app.models.schemas import ChatRequest, ChatResponse

class BaseLLMProvider(ABC):
    @abstractmethod
    async def generate(self, request:ChatRequest)-> ChatResponse:
        pass