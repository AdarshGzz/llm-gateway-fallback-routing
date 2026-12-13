from app.models.schemas import ChatRequest, ChatResponse
from app.services.provider_router import ProviderRouter

from app.core.exceptions import (
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderUnavailableError
)


RETRYABLE_ERRORS = (
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderUnavailableError
)


class LLMService:

    def __init__(self, router: ProviderRouter):
        self.router = router

    async def generate(self, request: ChatRequest) -> ChatResponse:

        providers = self.router.resolve(request.model)

        last_error = None

        for provider, actual_model in providers:

            provider_request = request.model_copy(
                update={"model": actual_model}
            )

            try:
                response = await provider.generate(provider_request)

                return response

            except RETRYABLE_ERRORS as error:
                last_error = error
                continue

        raise ProviderUnavailableError(
            "All configured LLM providers failed"
        ) from last_error