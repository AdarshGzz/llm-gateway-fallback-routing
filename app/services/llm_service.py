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
    ProviderUnavailableError,
)

from app.observability.metrics import (
    PROVIDER_ATTEMPTS,
    PROVIDER_ERRORS,
    GATEWAY_RETRIES,
    GATEWAY_FALLBACKS,
    CIRCUIT_STATE,
)


RETRYABLE_ERRORS = (
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)


class LLMService:

    def __init__(
        self,
        router: ProviderRouter,
        circuit_registry: CircuitBreakerRegistry | None = None,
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

    # --------------------------------------------------
    # Update Prometheus circuit-state gauge
    # --------------------------------------------------

    @staticmethod
    def record_circuit_state(provider_name, circuit_breaker):

        state_values = {
            "closed": 0,
            "half_open": 1,
            "open": 2,
        }

        state = circuit_breaker.state.value

        CIRCUIT_STATE.labels(
            provider=provider_name
        ).set(
            state_values[state]
        )

    # --------------------------------------------------
    # Generate LLM response
    # --------------------------------------------------

    async def generate(
        self,
        request: ChatRequest,
        request_id: str | None = None,
    ) -> ChatResponse:

        try:
            async with asyncio.timeout(self.gateway_timeout):

                providers = self.router.resolve(request.model)

                last_error = None

                # Track whether execution is moving between providers
                previous_provider = None

                for attempt, (
                    provider_name,
                    provider,
                    actual_model,
                ) in enumerate(providers, start=1):

                    # Record fallback transition when moving providers
                    if previous_provider is not None:

                        GATEWAY_FALLBACKS.labels(
                            provider=previous_provider
                        ).inc()

                    previous_provider = provider_name

                    circuit_breaker = (
                        self.circuit_registry.get_breaker(
                            provider_name
                        )
                    )

                    admission = (
                        await circuit_breaker.acquire_permission()
                    )

                    # Record current circuit state
                    self.record_circuit_state(
                        provider_name,
                        circuit_breaker,
                    )

                    if admission is None:

                        logger.warning(
                            "circuit_open_provider_skipped",
                            extra={
                                "request_id": request_id,
                                "provider": provider_name,
                                "attempt": attempt,
                            },
                        )

                        continue

                    provider_request = request.model_copy(
                        update={"model": actual_model}
                    )

                    try:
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
                                    "retry_number": retry_number,
                                },
                            )

                            # Count actual provider execution attempts
                            PROVIDER_ATTEMPTS.labels(
                                provider=provider_name,
                                model=actual_model,
                            ).inc()

                            start_time = time.perf_counter()

                            try:
                                response = await provider.generate(
                                    provider_request
                                )

                                latency_ms = (
                                    time.perf_counter() - start_time
                                ) * 1000

                                await circuit_breaker.complete_success(
                                    admission
                                )

                                self.record_circuit_state(
                                    provider_name,
                                    circuit_breaker,
                                )

                                logger.info(
                                    "provider_success",
                                    extra={
                                        "request_id": request_id,
                                        "provider": provider_name,
                                        "attempt": attempt,
                                        "retry_number": retry_number,
                                        "latency_ms": round(
                                            latency_ms, 2
                                        ),
                                    },
                                )

                                return response

                            except RETRYABLE_ERRORS as error:

                                PROVIDER_ERRORS.labels(
                                    provider=provider_name,
                                    error_type=type(error).__name__,
                                ).inc()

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
                                        "latency_ms": round(
                                            latency_ms, 2
                                        ),
                                    },
                                )

                                if retry_number >= self.max_retries:
                                    break

                                delay = calculate_backoff(
                                    retry_number + 1,
                                    self.retry_base_delay,
                                    self.retry_max_delay,
                                )

                                logger.info(
                                    "provider_retry",
                                    extra={
                                        "request_id": request_id,
                                        "provider": provider_name,
                                        "attempt": attempt,
                                        "retry_number": retry_number + 1,
                                        "delay_seconds": delay,
                                    },
                                )

                                GATEWAY_RETRIES.labels(
                                    provider=provider_name
                                ).inc()

                                await asyncio.sleep(delay)

                        # One circuit failure after retries exhausted
                        await circuit_breaker.complete_failure(
                            admission
                        )

                        self.record_circuit_state(
                            provider_name,
                            circuit_breaker,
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
                                "failure_count": circuit_breaker.failure_count,
                            },
                        )

                    except asyncio.CancelledError:

                        await asyncio.shield(
                            circuit_breaker.cancel_probe(admission)
                        )

                        self.record_circuit_state(
                            provider_name,
                            circuit_breaker,
                        )

                        raise

                    except Exception:

                        await circuit_breaker.cancel_probe(
                            admission
                        )

                        self.record_circuit_state(
                            provider_name,
                            circuit_breaker,
                        )

                        raise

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
                                ),
                            },
                        )

                logger.error(
                    "all_providers_failed",
                    extra={
                        "request_id": request_id,
                        "logical_model": request.model,
                        "attempts": len(providers),
                    },
                )

                raise ProviderUnavailableError(
                    "All configured LLM providers failed"
                ) from last_error

        except TimeoutError as error:

            logger.error(
                "gateway_timeout",
                extra={
                    "request_id": request_id,
                    "logical_model": request.model,
                    "error_type": "GatewayTimeout",
                    "latency_ms": round(
                        self.gateway_timeout * 1000, 2
                    ),
                },
            )

            raise ProviderTimeoutError(
                "Gateway request deadline exceeded"
            ) from error