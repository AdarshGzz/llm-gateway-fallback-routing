import os 
from dotenv import load_dotenv
from anthropic import AsyncAnthropic

from app.providers.base import BaseLLMProvider
from app.models.schemas import ChatRequest,ChatResponse,TokenUsage

load_dotenv()

class AnthropicProvider(BaseLLMProvider):
    def __init__(self):
        api_key = os.getenv("ANTHROPIC_API_KEY")

        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is not configured")

        self.client = AsyncAnthropic(
            api_key=api_key,
            max_retries=0,
            timeout=30.0
        )

    async def generate(self, request:ChatRequest)-> ChatResponse:
        system_message = []
        messages = []

        for message in request.messages:
            if message.role =="system":
                system_message.append(message.content)

            else:
                messages.append(message.model_dump())

        system_prompt = "\n".join(system_message)

        if not messages:
            raise ValueError(
                "Anthropic requires at least one conversation message"
            )

        params = {
            "model": request.model,
            "messages": messages,
            "max_tokens": request.max_tokens
        }

        if system_prompt:
            params["system"] = system_prompt

        response = await self.client.messages.create(**params)

        content = "".join(
            block.text
            for block in response.content
            if block.type == "text"
        )

        if not content:
            raise ValueError("Anthropic returned no text content")

        return ChatResponse(
            provider="anthropic",
            model=response.model,
            content=content,
            usage=TokenUsage(
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                total_tokens=(
                    response.usage.input_tokens
                    + response.usage.output_tokens
                )
            )
        )