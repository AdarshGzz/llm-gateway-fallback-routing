from decimal import Decimal


# Synthetic development pricing.
# These are NOT verified provider prices.

MODEL_PRICING = {
    "gpt-4o-mini": {
        "input_per_million": Decimal("0.15"),
        "output_per_million": Decimal("0.60")
    },
    "mock-model": {
        "input_per_million": Decimal("0"),
        "output_per_million": Decimal("0")
    }
}