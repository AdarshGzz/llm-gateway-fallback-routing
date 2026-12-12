from fastapi import APIRouter
from app.models.schemas import ChatRequest,ChatResponse,TokenUsage

from app.providers.mock_provider import MockLLMProvider
from app.services.llm_service import LLMService

router = APIRouter()

provider = MockLLMProvider()
llm_service = LLMService(provider)


@router.post("/chat/completions",response_model=ChatResponse)
async def chat_completion(request:ChatRequest):

    response = await llm_service.generate(request)

    return response