from fastapi import APIRouter
from app.models.schemas import ChatRequest,ChatResponse,TokenUsage

router = APIRouter()


@router.post("/chat/completions",response_model=ChatResponse)
async def chat_completion(request:ChatRequest):

    return ChatResponse(
        provider = "mock",
        model = request.model,
        content = "Hello! This is a mock response from LLM Gateway.",
        usage = TokenUsage(
                input_tokens=0,
                output_tokens=0,
                total_tokens=0
            )
    )