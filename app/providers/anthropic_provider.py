import os

from dotenv import load_dotenv

from anthropic import (
    AsyncAnthropic,
    APIConnectionError,
    APITimeoutError,
    RateLimitError,
    InternalServerError,
    BadRequestError,
    AuthenticationError,
    PermissionDeniedError,
    APIStatusError
)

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


class AnthropicProvider(BaseLLMProvider):

    def __init__(self):

        api_key = os.getenv("ANTHROPIC_API_KEY")

        if not api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY is not configured"
            )
            
        try:
            timeout = float(os.getenv("ANTHROPIC_TIMEOUT", "20"))

            if not 0 < timeout <= 300:
                raise ValueError(
                    "ANTHROPIC_TIMEOUT must be between 0 and 300 seconds"
                )

        except ValueError as error:
            raise ValueError(
                "Invalid ANTHROPIC_TIMEOUT configuration"
            ) from error

        self.client = AsyncAnthropic(
            api_key=api_key,
            max_retries=0,
            timeout=timeout
        )

    async def generate(self, request: ChatRequest) -> ChatResponse:

        system_message = []
        messages = []

        # Separate system instructions from conversation messages
        for message in request.messages:

            if message.role == "system":
                system_message.append(message.content)

            else:
                messages.append(message.model_dump())

        system_prompt = "\n".join(system_message)

        if not messages:
            raise ProviderInvalidRequestError(
                "Anthropic requires at least one conversation message"
            )

        params = {
            "model": request.model,
            "messages": messages,
            "max_tokens": request.max_tokens
        }

        if system_prompt:
            params["system"] = system_prompt

        # Send request to Anthropic
        try:
            response = await self.client.messages.create(**params)

        # Handle timeout errors
        except APITimeoutError as error:
            raise ProviderTimeoutError(
                "Anthropic provider request timed out"
            ) from error

        # Handle connection errors
        except APIConnectionError as error:
            raise ProviderConnectionError(
                "Unable to connect to Anthropic provider"
            ) from error

        # Handle rate limiting
        except RateLimitError as error:
            raise ProviderRateLimitError(
                "Anthropic provider rate limit exceeded"
            ) from error

        # Handle provider server errors
        except InternalServerError as error:
            raise ProviderUnavailableError(
                f"Anthropic provider unavailable: HTTP {error.status_code}"
            ) from error

        # Handle invalid requests
        except BadRequestError as error:
            raise ProviderInvalidRequestError(
                "Anthropic rejected invalid request: HTTP 400"
            ) from error

        # Handle authentication failures
        except AuthenticationError as error:
            raise ProviderAuthenticationError(
                "Anthropic authentication failed: HTTP 401"
            ) from error

        # Handle permission failures
        except PermissionDeniedError as error:
            raise ProviderPermissionError(
                "Anthropic permission denied: HTTP 403"
            ) from error

        # Handle remaining API status errors
        except APIStatusError as error:

            status_code = error.status_code

            if status_code == 422:
                raise ProviderInvalidRequestError(
                    "Anthropic rejected invalid request: HTTP 422"
                ) from error

            elif status_code in (500, 502, 503, 504):
                raise ProviderUnavailableError(
                    f"Anthropic provider unavailable: HTTP {status_code}"
                ) from error

            else:
                raise ProviderError(
                    f"Unexpected Anthropic HTTP error: {status_code}"
                ) from error

        # Extract text from Anthropic response
        content = "".join(
            block.text
            for block in response.content
            if block.type == "text"
        )

        if not content:
            raise ValueError(
                "Anthropic returned no text content"
            )

        # Convert Anthropic response into gateway format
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