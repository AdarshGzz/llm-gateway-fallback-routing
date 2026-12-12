import os
from dotenv import load_dotenv
from openai import AsyncOpenAI

from app.providers.base import BaseLLMProvider
from app.models.schemas import ChatResponse, ChatRequest,TokenUsage

load_dotenv()

class OpenAIProvider(BaseLLMProvider):
    def __init__(self):
        api_key = os.getenv("OPENAI_API_KEY")

        if not api_key:
            raise ValueError("OPENAI_API_KEY is not configured")

        self.client = AsyncOpenAI(
            api_key=api_key,
            max_retries=0,
            timeout=30.0
        )

    async def generate(self , request: ChatRequest)-> ChatResponse:

        messages = [
            message.model_dump()
            for message in request.messages
        ]

        response = await self.client.chat.completions.create(
            model = request.model,
            messages= messages,
            temperature = request.temperature,
            max_completion_token = request.max_tokens
        )

        if not response.choices:
            raise ValueError("OpenAI returned no completion choices")

        content = response.choices[0].message.content

        if content is None:
            raise ValueError("OpenAI returned no text context")

        usage =  response.usage

        return ChatResponse(
            provider = "openai",
            model = response.model,
            content = content,
            usage = TokenUsage(
                input_tokens=usage.prompt_tokens if usage else 0,
                output_tokens=usage.completion_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0
            )
        )