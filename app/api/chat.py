from fastapi import APIRouter, HTTPException
from app.models.schemas import ChatRequest,ChatResponse,TokenUsage

from app.core.provider_registry import create_provider_registry
from app.services.provider_router import ProviderRouter
from app.services.llm_service import LLMService

router = APIRouter()

providers = create_provider_registry()

provider_router = ProviderRouter(providers)

llm_service = LLMService(provider_router)


@router.post("/chat/completions",response_model=ChatResponse)
async def chat_completion(request:ChatRequest):

    try:
        response = await llm_service.generate(request)
        return response

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail = str(error)
        ) from error