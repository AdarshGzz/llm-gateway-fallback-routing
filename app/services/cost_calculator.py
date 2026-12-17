from decimal import Decimal, ROUND_HALF_UP

from app.core.pricing_config import MODEL_PRICING


class CostCalculator:

    @staticmethod
    def calculate(
        model: str,
        input_tokens: int,
        output_tokens: int
    ) -> Decimal:

        if input_tokens < 0 or output_tokens < 0:
            raise ValueError(
                "Token counts cannot be negative"
            )

        pricing = MODEL_PRICING.get(model)

        if pricing is None:
            raise ValueError(
                f"Pricing not configured for model: {model}"
            )

        input_cost = (
            Decimal(input_tokens)
            * pricing["input_per_million"]
            / Decimal("1000000")
        )

        output_cost = (
            Decimal(output_tokens)
            * pricing["output_per_million"]
            / Decimal("1000000")
        )

        total_cost = input_cost + output_cost

        return total_cost.quantize(
            Decimal("0.00000001"),
            rounding=ROUND_HALF_UP
        )