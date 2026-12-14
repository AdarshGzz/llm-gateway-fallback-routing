import os

from dotenv import load_dotenv

from openai import (
    AsyncOpenAI,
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


class OpenAIProvider(BaseLLMProvider):

    def __init__(self):

        api_key = os.getenv("OPENAI_API_KEY")

        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY is not configured"
            )

        # Read and validate timeout configuration
        try:
            timeout = float(os.getenv("OPENAI_TIMEOUT", "15"))

            if not 0 < timeout <= 300:
                raise ValueError(
                    "OPENAI_TIMEOUT must be between 0 and 300 seconds"
                )

        except ValueError as error:
            raise ValueError(
                "Invalid OPENAI_TIMEOUT configuration"
            ) from error

        # Initialize asynchronous OpenAI client
        self.client = AsyncOpenAI(
            api_key=api_key,
            max_retries=0,
            timeout=timeout
        )

    async def generate(self, request: ChatRequest) -> ChatResponse:

        messages = [
            message.model_dump()
            for message in request.messages
        ]

        # Send request to OpenAI
        try:
            response = await self.client.chat.completions.create(
                model=request.model,
                messages=messages,
                temperature=request.temperature,
                max_completion_tokens=request.max_tokens
            )

        # Handle timeout errors
        except APITimeoutError as error:
            raise ProviderTimeoutError(
                "OpenAI provider request timed out"
            ) from error

        # Handle connection errors
        except APIConnectionError as error:
            raise ProviderConnectionError(
                "Unable to connect to OpenAI provider"
            ) from error

        # Handle rate limiting
        except RateLimitError as error:
            raise ProviderRateLimitError(
                "OpenAI provider rate limit exceeded"
            ) from error

        # Handle provider server errors
        except InternalServerError as error:
            raise ProviderUnavailableError(
                f"OpenAI provider unavailable: HTTP {error.status_code}"
            ) from error

        # Handle invalid requests
        except BadRequestError as error:
            raise ProviderInvalidRequestError(
                "OpenAI rejected invalid request: HTTP 400"
            ) from error

        # Handle authentication failures
        except AuthenticationError as error:
            raise ProviderAuthenticationError(
                "OpenAI authentication failed: HTTP 401"
            ) from error

        # Handle permission failures
        except PermissionDeniedError as error:
            raise ProviderPermissionError(
                "OpenAI permission denied: HTTP 403"
            ) from error

        # Handle remaining API status errors
        except APIStatusError as error:

            status_code = error.status_code

            if status_code == 422:
                raise ProviderInvalidRequestError(
                    "OpenAI rejected invalid request: HTTP 422"
                ) from error

            elif status_code in (500, 502, 503, 504):
                raise ProviderUnavailableError(
                    f"OpenAI provider unavailable: HTTP {status_code}"
                ) from error

            else:
                raise ProviderError(
                    f"Unexpected OpenAI HTTP error: {status_code}"
                ) from error

        # Validate response
        if not response.choices:
            raise ValueError(
                "OpenAI returned no completion choices"
            )

        content = response.choices[0].message.content

        if content is None:
            raise ValueError(
                "OpenAI returned no text content"
            )

        usage = response.usage

        # Convert OpenAI response into gateway format
        return ChatResponse(
            provider="openai",
            model=response.model,
            content=content,
            usage=TokenUsage(
                input_tokens=usage.prompt_tokens if usage else 0,
                output_tokens=usage.completion_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0
            )
        )