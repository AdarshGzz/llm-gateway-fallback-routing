import os
import math

from app.core.circuit_breaker import CircuitBreaker


class CircuitBreakerRegistry:

    def __init__(self):

        try:
            failure_threshold = int(
                os.getenv("CIRCUIT_FAILURE_THRESHOLD", "5")
            )

            recovery_timeout = float(
                os.getenv("CIRCUIT_RECOVERY_TIMEOUT", "30")
            )

            if not 1 <= failure_threshold <= 100:
                raise ValueError(
                    "Invalid failure threshold"
                )

            if (
                not math.isfinite(recovery_timeout)
                or not 0 < recovery_timeout <= 3600
            ):
                raise ValueError(
                    "Invalid recovery timeout"
                )

        except ValueError as error:
            raise ValueError(
                "Invalid circuit breaker configuration"
            ) from error

        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout

        self.breakers: dict[str, CircuitBreaker] = {}

    def get_breaker(self, provider_name: str) -> CircuitBreaker:

        if provider_name not in self.breakers:

            self.breakers[provider_name] = CircuitBreaker(
                failure_threshold=self.failure_threshold,
                recovery_timeout=self.recovery_timeout
            )

        return self.breakers[provider_name]