import os
import math
import asyncio
import logging
import time

from app.models.schemas import ChatRequest, ChatResponse
from app.services.provider_router import ProviderRouter
from app.core.retry_policy import calculate_backoff
from app.core.circuit_registry import CircuitBreakerRegistry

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

    def __init__(
        self,
        router: ProviderRouter,
        circuit_registry: CircuitBreakerRegistry | None = None
    ):

        self.router = router

        self.circuit_registry = (
            circuit_registry
            if circuit_registry is not None
            else CircuitBreakerRegistry()
        )

        # Gateway timeout configuration
        try:
            timeout = float(
                os.getenv("GATEWAY_TIMEOUT", "30")
            )

            if not math.isfinite(timeout) or not 0 < timeout <= 300:
                raise ValueError(
                    "GATEWAY_TIMEOUT must be between 0 and 300 seconds"
                )

        except ValueError as error:
            raise ValueError(
                "Invalid GATEWAY_TIMEOUT configuration"
            ) from error

        self.gateway_timeout = timeout

        # Retry configuration
        try:
            max_retries = int(
                os.getenv("MAX_RETRIES", "2")
            )

            retry_base_delay = float(
                os.getenv("RETRY_BASE_DELAY", "0.2")
            )

            retry_max_delay = float(
                os.getenv("RETRY_MAX_DELAY", "2.0")
            )

            if not 0 <= max_retries <= 5:
                raise ValueError(
                    "MAX_RETRIES must be between 0 and 5"
                )

            if (
                not math.isfinite(retry_base_delay)
                or not 0 < retry_base_delay <= 10
            ):
                raise ValueError(
                    "Invalid RETRY_BASE_DELAY"
                )

            if (
                not math.isfinite(retry_max_delay)
                or not 0 < retry_max_delay <= 30
            ):
                raise ValueError(
                    "Invalid RETRY_MAX_DELAY"
                )

            if retry_max_delay < retry_base_delay:
                raise ValueError(
                    "RETRY_MAX_DELAY cannot be less than RETRY_BASE_DELAY"
                )

        except ValueError as error:
            raise ValueError(
                "Invalid retry configuration"
            ) from error

        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.retry_max_delay = retry_max_delay

    async def generate(
        self,
        request: ChatRequest,
        request_id: str | None = None
    ) -> ChatResponse:

        try:
            # Enforce the overall gateway deadline
            async with asyncio.timeout(self.gateway_timeout):

                providers = self.router.resolve(request.model)

                last_error = None

                # Iterate through primary and fallback providers
                for attempt, (provider_name, provider, actual_model) in enumerate(
                    providers,
                    start=1
                ):

                    # Retrieve shared circuit breaker
                    circuit_breaker = self.circuit_registry.get_breaker(
                        provider_name
                    )

                    # Check circuit permission
                    admission = await circuit_breaker.acquire_permission()

                    if admission is None:

                        logger.warning(
                            "circuit_open_provider_skipped",
                            extra={
                                "request_id": request_id,
                                "provider": provider_name,
                                "attempt": attempt
                            }
                        )

                        continue

                    provider_request = request.model_copy(
                        update={"model": actual_model}
                    )

                    try:
                        # Initial attempt + configured retries
                        for retry_number in range(
                            self.max_retries + 1
                        ):

                            logger.info(
                                "provider_attempt",
                                extra={
                                    "request_id": request_id,
                                    "provider": provider_name,
                                    "model": actual_model,
                                    "attempt": attempt,
                                    "retry_number": retry_number
                                }
                            )

                            start_time = time.perf_counter()

                            try:
                                response = await provider.generate(
                                    provider_request
                                )

                                latency_ms = (
                                    time.perf_counter() - start_time
                                ) * 1000

                                # Record successful circuit execution
                                await circuit_breaker.complete_success(
                                    admission
                                )

                                logger.info(
                                    "provider_success",
                                    extra={
                                        "request_id": request_id,
                                        "provider": provider_name,
                                        "attempt": attempt,
                                        "retry_number": retry_number,
                                        "latency_ms": round(latency_ms, 2)
                                    }
                                )

                                return response

                            except RETRYABLE_ERRORS as error:

                                latency_ms = (
                                    time.perf_counter() - start_time
                                ) * 1000

                                last_error = error

                                logger.warning(
                                    "provider_failed",
                                    extra={
                                        "request_id": request_id,
                                        "provider": provider_name,
                                        "attempt": attempt,
                                        "retry_number": retry_number,
                                        "error_type": type(error).__name__,
                                        "latency_ms": round(latency_ms, 2)
                                    }
                                )

                                # Stop retrying this provider
                                if retry_number >= self.max_retries:
                                    break

                                # Calculate exponential backoff
                                delay = calculate_backoff(
                                    retry_number + 1,
                                    self.retry_base_delay,
                                    self.retry_max_delay
                                )

                                logger.info(
                                    "provider_retry",
                                    extra={
                                        "request_id": request_id,
                                        "provider": provider_name,
                                        "attempt": attempt,
                                        "retry_number": retry_number + 1,
                                        "delay_seconds": delay
                                    }
                                )

                                # Gateway deadline also applies here
                                await asyncio.sleep(delay)

                        # Record ONE failure after retries are exhausted
                        await circuit_breaker.complete_failure(
                            admission
                        )

                        logger.warning(
                            "provider_execution_failed",
                            extra={
                                "request_id": request_id,
                                "provider": provider_name,
                                "attempt": attempt,
                                "error_type": (
                                    type(last_error).__name__
                                    if last_error else None
                                ),
                                "circuit_state": circuit_breaker.state.value,
                                "failure_count": circuit_breaker.failure_count
                            }
                        )

                    # Gateway deadline or external task cancellation
                    except asyncio.CancelledError:

                        await asyncio.shield(
                            circuit_breaker.cancel_probe(admission)
                        )

                        raise

                    # Unexpected or non-retryable provider error
                    except Exception:

                        await circuit_breaker.cancel_probe(
                            admission
                        )

                        raise

                    # Move to next provider after retries are exhausted
                    if attempt < len(providers):

                        logger.info(
                            "provider_fallback",
                            extra={
                                "request_id": request_id,
                                "provider": provider_name,
                                "attempt": attempt,
                                "error_type": (
                                    type(last_error).__name__
                                    if last_error else None
                                )
                            }
                        )

                # Every configured provider failed or was skipped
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

        # Overall gateway deadline exceeded
        except TimeoutError as error:

            logger.error(
                "gateway_timeout",
                extra={
                    "request_id": request_id,
                    "logical_model": request.model,
                    "error_type": "GatewayTimeout",
                    "latency_ms": round(
                        self.gateway_timeout * 1000,
                        2
                    )
                }
            )

            raise ProviderTimeoutError(
                "Gateway request deadline exceeded"
            ) from error