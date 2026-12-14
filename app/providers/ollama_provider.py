import os

import httpx
from dotenv import load_dotenv

from app.providers.base import BaseLLMProvider
from app.models.schemas import ChatRequest, ChatResponse, TokenUsage

from app.core.exceptions import (
    ProviderError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderUnavailableError,
    ProviderInvalidRequestError,
    ProviderAuthenticationError,
    ProviderPermissionError
)


load_dotenv()


class OllamaProvider(BaseLLMProvider):

    def __init__(self):

        base_url = os.getenv(
            "OLLAMA_BASE_URL",
            "http://localhost:11434"
        )
        
        try:
            timeout = float(os.getenv("OLLAMA_TIMEOUT", "10"))

            if not 0 < timeout <= 300:
                raise ValueError(
                    "OLLAMA_TIMEOUT must be between 0 and 300 seconds"
                )

        except ValueError as error:
            raise ValueError(
                "Invalid OLLAMA_TIMEOUT configuration"
            ) from error

        self.client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout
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

        # Send request and handle provider errors
        try:
            response = await self.client.post(
                "/api/chat",
                json=payload
            )

            response.raise_for_status()

        # Connection timeout, read timeout, etc.
        except httpx.TimeoutException as error:
            raise ProviderTimeoutError(
                "Ollama provider request timed out"
            ) from error

        # Unable to establish connection
        except httpx.ConnectError as error:
            raise ProviderConnectionError(
                "Unable to connect to Ollama provider"
            ) from error

        # Handle HTTP status errors
        except httpx.HTTPStatusError as error:

            status_code = error.response.status_code

            if status_code == 429:
                raise ProviderRateLimitError(
                    "Ollama provider rate limit exceeded"
                ) from error

            elif status_code in (500, 502, 503, 504):
                raise ProviderUnavailableError(
                    f"Ollama provider unavailable: HTTP {status_code}"
                ) from error

            elif status_code == 401:
                raise ProviderAuthenticationError(
                    "Ollama authentication failed: HTTP 401"
                ) from error

            elif status_code == 403:
                raise ProviderPermissionError(
                    "Ollama permission denied: HTTP 403"
                ) from error

            elif status_code in (400, 422):
                raise ProviderInvalidRequestError(
                    f"Ollama rejected invalid request: HTTP {status_code}"
                ) from error

            else:
                raise ProviderError(
                    f"Unexpected Ollama HTTP error: {status_code}"
                ) from error

        # Process successful response
        data = response.json()

        content = data["message"]["content"]

        if not content:
            raise ValueError(
                "Ollama returned empty content"
            )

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