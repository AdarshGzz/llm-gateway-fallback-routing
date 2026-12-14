import asyncio
import time
from enum import Enum



class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0
    ):

        if failure_threshold < 1:
            raise ValueError(
                "failure_threshold must be at least 1"
            )

        if recovery_timeout <= 0:
            raise ValueError(
                "recovery_timeout must be positive"
            )

        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout

        # Initial circuit breaker state
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.opened_at = None
        self.lock = asyncio.Lock()
        self.generation = 0
        self.probe_in_progress = False

    def record_failure(self):

        if self.state == CircuitState.HALF_OPEN:

            self.state = CircuitState.OPEN
            self.opened_at = time.monotonic()
            self.failure_count = self.failure_threshold
            self.probe_in_progress = False

            return

        if self.state == CircuitState.OPEN:
            return

        self.failure_count += 1

        if self.failure_count >= self.failure_threshold:

            self.state = CircuitState.OPEN
            self.opened_at = time.monotonic()
            self.generation += 1



    def record_success(self):

        self.failure_count = 0
        self.state = CircuitState.CLOSED
        self.opened_at = None
        self.probe_in_progress = False
        
    def allow_request(self) -> bool:

        if self.state == CircuitState.CLOSED:
            return True

        if self.state == CircuitState.OPEN:
            elapsed = time.monotonic() - self.opened_at
            if elapsed < self.recovery_timeout:
                return False

            self.state = CircuitState.HALF_OPEN
            self.probe_in_progress = True
            return True

        if self.state == CircuitState.HALF_OPEN:

            self.state = CircuitState.OPEN
            self.opened_at = time.monotonic()
            self.failure_count = self.failure_threshold
            self.probe_in_progress = False
            self.generation += 1

            return
        return False
    
    
    async def acquire_permission(self) -> int | None:

        async with self.lock:

            allowed = self.allow_request()

            if not allowed:
                return None

            return self.generation
