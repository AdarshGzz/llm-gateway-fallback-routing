import math
import os

from decimal import Decimal

from app.models.schemas import ChatRequest
from app.services.provider_router import ProviderRouter
from app.services.cost_calculator import CostCalculator
from app.core.pricing_config import MODEL_PRICING


class BudgetReservationCalculator:

    def __init__(self, router: ProviderRouter):
        self.router = router

        self.max_input_chars = int(
            os.getenv("BUDGET_MAX_INPUT_CHARS", "16000")
        )

        self.max_output_tokens = int(
            os.getenv("BUDGET_MAX_OUTPUT_TOKENS", "2048")
        )

        self.max_retries = int(
            os.getenv("MAX_RETRIES", "2")
        )

        if self.max_input_chars <= 0:
            raise ValueError("BUDGET_MAX_INPUT_CHARS must be positive")

        if self.max_output_tokens <= 0:
            raise ValueError("BUDGET_MAX_OUTPUT_TOKENS must be positive")

        if not 0 <= self.max_retries <= 5:
            raise ValueError("MAX_RETRIES must be between 0 and 5")

    def calculate(self, request: ChatRequest) -> Decimal:

        total_chars = sum(
            len(message.content)
            for message in request.messages
        )

        if total_chars > self.max_input_chars:
            raise ValueError(
                "Request exceeds maximum allowed input size"
            )

        if not 1 <= request.max_tokens <= self.max_output_tokens:
            raise ValueError(
                "Request max_tokens is outside allowed budget limits"
            )

        # Conservative development estimate:
        # One input character is treated as one token.
        estimated_input_tokens = total_chars

        providers = self.router.resolve(request.model)

        total_exposure = Decimal("0.00000000")

        attempts_per_provider = self.max_retries + 1

        for provider_name, provider, actual_model in providers:

            if actual_model not in MODEL_PRICING:
                raise ValueError(
                    f"Pricing not configured for model: {actual_model}"
                )

            estimated_attempt_cost = CostCalculator.calculate(
                model=actual_model,
                input_tokens=estimated_input_tokens,
                output_tokens=request.max_tokens
            )

            total_exposure += (
                estimated_attempt_cost
                * attempts_per_provider
            )

        return total_exposure.quantize(
            Decimal("0.00000001")
        )