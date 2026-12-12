import os

import httpx
from dotenv import load_dotenv

from app.providers.base import BaseLLMProvider
from app.models.schemas import ChatRequest, ChatResponse,TokenUsage


load_dotenv()


class OllamaProvider(BaseLLMProvider):

    def __init__(self):

        base_url = os.getenv(
            "OLLAMA_BASE_URL",
            "http://localhost:11434"
        )

        self.client = httpx.AsyncClient(
            base_url=base_url,
            timeout=30.0
        )

    async def generate(self, request: ChatRequest) -> ChatResponse:

        messages = [
            message.model_dump()
            for message in request.messages
        ]

        payload = {
            "model": request.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens
            }
        }

        response = await self.client.post(
            "/api/chat",
            json=payload
        )

        response.raise_for_status()

        data = response.json()

        content = data["message"]["content"]

        if not content:
            raise ValueError("Ollama returned empty content")

        input_tokens = data.get("prompt_eval_count", 0)
        output_tokens = data.get("eval_count", 0)

        return ChatResponse(
            provider="ollama",
            model=data["model"],
            content=content,
            usage=TokenUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens
            )
        )