import asyncio
import math
import time
import uuid

from dataclasses import dataclass
from enum import Enum


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass(frozen=True)
class CircuitAdmission:
    generation: int
    request_id: str
    is_probe: bool = False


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

        if (
            not math.isfinite(recovery_timeout)
            or recovery_timeout <= 0
        ):
            raise ValueError(
                "recovery_timeout must be a positive finite number"
            )

        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout

        # Circuit state
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.opened_at = None

        # Concurrency protection
        self.lock = asyncio.Lock()

        # Circuit lifecycle tracking
        self.generation = 0

        # Recovery probe tracking
        self.probe_in_progress = False
        self.active_probe_id = None

    def _open_circuit(self):

        self.state = CircuitState.OPEN
        self.opened_at = time.monotonic()

        self.failure_count = self.failure_threshold

        self.probe_in_progress = False
        self.active_probe_id = None

        # Invalidate requests from older generations
        self.generation += 1

    def _close_circuit(self):

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.opened_at = None

        self.probe_in_progress = False
        self.active_probe_id = None

    def _record_failure(self):

        if self.state == CircuitState.HALF_OPEN:

            # Failed recovery probe
            self._open_circuit()
            return

        if self.state == CircuitState.OPEN:
            return

        self.failure_count += 1

        if self.failure_count >= self.failure_threshold:
            self._open_circuit()

    def _record_success(self):

        self._close_circuit()

    def _allow_request(self) -> bool:

        if self.state == CircuitState.CLOSED:
            return True

        if self.state == CircuitState.OPEN:

            elapsed = time.monotonic() - self.opened_at

            if elapsed < self.recovery_timeout:
                return False

            # Recovery window reached
            self.state = CircuitState.HALF_OPEN
            self.probe_in_progress = True

            return True

        if self.state == CircuitState.HALF_OPEN:

            # Only one recovery probe is allowed
            return False

        return False

    async def acquire_permission(
        self
    ) -> CircuitAdmission | None:

        async with self.lock:

            allowed = self._allow_request()

            if not allowed:
                return None

            request_id = str(uuid.uuid4())

            is_probe = (
                self.state == CircuitState.HALF_OPEN
            )

            if is_probe:
                self.active_probe_id = request_id

            return CircuitAdmission(
                generation=self.generation,
                request_id=request_id,
                is_probe=is_probe
            )

    def _is_valid_admission(
        self,
        admission: CircuitAdmission
    ) -> bool:

        if admission.generation != self.generation:
            return False

        if self.state == CircuitState.HALF_OPEN:

            return (
                admission.is_probe
                and admission.request_id == self.active_probe_id
            )

        if self.state == CircuitState.CLOSED:

            return not admission.is_probe

        return False

    async def complete_success(
        self,
        admission: CircuitAdmission
    ):

        async with self.lock:

            if not self._is_valid_admission(admission):
                return

            self._record_success()

    async def complete_failure(
        self,
        admission: CircuitAdmission
    ):

        async with self.lock:

            if not self._is_valid_admission(admission):
                return

            self._record_failure()

    async def cancel_probe(
        self,
        admission: CircuitAdmission
    ):

        async with self.lock:

            if not admission.is_probe:
                return

            if not self._is_valid_admission(admission):
                return

            # Cancelled recovery probe reopens circuit
            self._open_circuit()