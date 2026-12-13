import logging
import time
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


logger = logging.getLogger(__name__)

class LLMService:

    def __init__(self, router: ProviderRouter):
        self.router = router

    async def generate(self,request: ChatRequest, request_id: str | None = None) -> ChatResponse:
        providers = self.router.resolve(request.model)

        last_error = None

        for attempt, (provider, actual_model) in enumerate(
            providers, start=1
        ):

            provider_name = type(provider).__name__

            provider_request = request.model_copy(
                update={"model": actual_model}
            )
            
            logger.info(
                "provider_attempt request_id=%s provider=%s model=%s attempt=%d",
                request_id,
                provider_name,
                actual_model,
                attempt
            )

            start_time = time.perf_counter()

            try:
                response = await provider.generate(provider_request)

                latency_ms = (
                    time.perf_counter() - start_time
                ) * 1000

                logger.info(
                    "provider_success request_id=%s provider=%s attempt=%d latency_ms=%.2f",
                    request_id,
                    provider_name,
                    attempt,
                    latency_ms
                )

                return response

            except RETRYABLE_ERRORS as error:

                latency_ms = (
                    time.perf_counter() - start_time
                ) * 1000

                logger.warning(
                    "provider_failed request_id=%s provider=%s attempt=%d error_type=%s latency_ms=%.2f",
                    request_id,
                    provider_name,
                    attempt,
                    type(error).__name__,
                    latency_ms
                )

                last_error = error
                continue

        logger.error(
            "all_providers_failed request_id=%s logical_model=%s attempts=%d",
            request_id,
            request.model,
            len(providers)
        )

        raise ProviderUnavailableError(
            "All configured LLM providers failed"
        ) from last_error