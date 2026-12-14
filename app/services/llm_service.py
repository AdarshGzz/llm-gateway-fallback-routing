import os
import math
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

        try:
            timeout = float(os.getenv("GATEWAY_TIMEOUT", "30"))

            if not math.isfinite(timeout) or not 0 < timeout <= 300:
                raise ValueError(
                    "GATEWAY_TIMEOUT must be between 0 and 300 seconds"
                )

        except ValueError as error:
            raise ValueError(
                "Invalid GATEWAY_TIMEOUT configuration"
            ) from error

        self.gateway_timeout = timeout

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
                "provider_attempt",
                extra={
                    "request_id": request_id,
                    "provider": provider_name,
                    "model": actual_model,
                    "attempt": attempt
                }
            )

            start_time = time.perf_counter()

            try:
                response = await provider.generate(provider_request)

                latency_ms = (
                    time.perf_counter() - start_time
                ) * 1000

                logger.info(
                    "provider_success",
                    extra={
                        "request_id": request_id,
                        "provider": provider_name,
                        "attempt": attempt,
                        "latency_ms": round(latency_ms, 2)
                    }
                )

                return response

            except RETRYABLE_ERRORS as error:

                latency_ms = (
                    time.perf_counter() - start_time
                ) * 1000

                logger.warning(
                    "provider_failed",
                    extra={
                        "request_id": request_id,
                        "provider": provider_name,
                        "attempt": attempt,
                        "error_type": type(error).__name__,
                        "latency_ms": round(latency_ms, 2)
                    }
                )


                last_error = error
                continue

        logger.error(
            "all_providers_failed",
            extra={
                "request_id": request_id,
                "logical_model": request.model,
                "attempts": len(providers)
            }
        )

        raise ProviderUnavailableError(
            "All configured LLM providers failed"
        ) from last_error