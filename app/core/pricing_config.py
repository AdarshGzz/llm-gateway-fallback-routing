from decimal import Decimal


# Synthetic development pricing.
# These values are NOT verified provider prices.
#
# Costs are USD per 1 million tokens.
#
# Local Ollama pricing represents zero external API charges.
# It excludes infrastructure and compute costs.

MODEL_PRICING = {
    "gpt-4o-mini": {
        "input_per_million": Decimal("0.15"),
        "output_per_million": Decimal("0.60"),
    },

    "mock-model": {
        "input_per_million": Decimal("0"),
        "output_per_million": Decimal("0"),
    },

    "llama3.2": {
        "input_per_million": Decimal("0"),
        "output_per_million": Decimal("0"),
    },
}