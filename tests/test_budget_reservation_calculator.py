import os

from decimal import Decimal
from unittest.mock import patch

from app.models.schemas import ChatRequest, ChatMessage

from app.services.budget_reservation_calculator import (
    BudgetReservationCalculator
)

from app.services.provider_router import ProviderRouter
from app.services.cost_calculator import CostCalculator

from app.core.pricing_config import MODEL_PRICING
from app.core.routing_config import ROUTING_CONFIG


# --------------------------------------------------
# Dummy provider for routing tests
# --------------------------------------------------

class DummyProvider:
    pass


# --------------------------------------------------
# Test helpers
# --------------------------------------------------

def build_request(
    model: str,
    content: str = "Hello",
    max_tokens: int = 100
) -> ChatRequest:

    return ChatRequest(
        model=model,
        messages=[
            ChatMessage(
                role="user",
                content=content
            )
        ],
        max_tokens=max_tokens
    )


def build_calculator(
    providers=None
) -> BudgetReservationCalculator:

    if providers is None:
        providers = {
            "mock": DummyProvider(),
            "openai": DummyProvider(),
            "anthropic": DummyProvider(),
            "ollama": DummyProvider()
        }

    router = ProviderRouter(providers)

    return BudgetReservationCalculator(router)


def expect_value_error(
    callback,
    expected_message: str | None = None
):

    try:
        callback()

    except ValueError as error:

        if expected_message is not None:
            assert expected_message in str(error)

        return

    raise AssertionError("Expected ValueError")


# --------------------------------------------------
# Test 1: Zero-cost local route
# --------------------------------------------------

def test_zero_cost_route():

    calculator = build_calculator()

    result = calculator.calculate(
        build_request("local-chat")
    )

    assert result == Decimal("0.00000000")

    print("Test 1: Zero-cost local route: PASS")


# --------------------------------------------------
# Test 2: Unpriced Anthropic fallback
# --------------------------------------------------

def test_unpriced_fallback():

    calculator = build_calculator()

    expect_value_error(
        lambda: calculator.calculate(
            build_request("general-chat")
        ),
        "Pricing not configured"
    )

    print("Test 2: Unpriced fallback rejected: PASS")


# --------------------------------------------------
# Test 3: Input character limit
# --------------------------------------------------

def test_input_character_limit():

    calculator = build_calculator()

    expect_value_error(
        lambda: calculator.calculate(
            build_request(
                "local-chat",
                content="A" * 16001
            )
        ),
        "maximum allowed input size"
    )

    print("Test 3: Input character limit: PASS")


# --------------------------------------------------
# Test 4: Output token limit
# --------------------------------------------------

def test_output_token_limit():

    calculator = build_calculator()

    expect_value_error(
        lambda: calculator.calculate(
            build_request(
                "local-chat",
                max_tokens=2049
            )
        ),
        "max_tokens"
    )

    print("Test 4: Output token limit: PASS")


# --------------------------------------------------
# Test 5: Zero output tokens
# --------------------------------------------------

def test_zero_output_tokens():

    calculator = build_calculator()

    expect_value_error(
        lambda: calculator.calculate(
            build_request(
                "local-chat",
                max_tokens=0
            )
        ),
        "max_tokens"
    )

    print("Test 5: Zero output tokens rejected: PASS")


# --------------------------------------------------
# Test 6: Unknown logical model
# --------------------------------------------------

def test_unknown_logical_model():

    calculator = build_calculator()

    expect_value_error(
        lambda: calculator.calculate(
            build_request("unknown-model")
        ),
        "Unknown logical model"
    )

    print("Test 6: Unknown logical model rejected: PASS")


# --------------------------------------------------
# Test 7: No registered providers
# --------------------------------------------------

def test_no_registered_providers():

    calculator = build_calculator(
        providers={}
    )

    expect_value_error(
        lambda: calculator.calculate(
            build_request("local-chat")
        ),
        "No registered providers"
    )

    print("Test 7: No registered providers rejected: PASS")


# --------------------------------------------------
# Test 8: Priced model calculation
# --------------------------------------------------

def test_priced_model_calculation():

    # Temporarily create a route using only OpenAI
    temporary_route = {
        "primary": {
            "provider": "openai",
            "model": "gpt-4o-mini"
        },
        "fallbacks": []
    }

    with patch.dict(
        ROUTING_CONFIG,
        {"test-priced": temporary_route}
    ):

        calculator = build_calculator(
            providers={
                "openai": DummyProvider()
            }
        )

        request = build_request(
            model="test-priced",
            content="Hello",
            max_tokens=100
        )

        result = calculator.calculate(request)

        expected_single_attempt = CostCalculator.calculate(
            model="gpt-4o-mini",
            input_tokens=5,
            output_tokens=100
        )

        expected = (
            expected_single_attempt
            * Decimal(calculator.max_retries + 1)
        ).quantize(Decimal("0.00000001"))

        assert result == expected

    print("Test 8: Priced model calculation: PASS")


# --------------------------------------------------
# Test 9: Retry exposure calculation
# --------------------------------------------------

def test_retry_exposure():

    temporary_route = {
        "primary": {
            "provider": "openai",
            "model": "gpt-4o-mini"
        },
        "fallbacks": []
    }

    with patch.dict(
        ROUTING_CONFIG,
        {"test-retries": temporary_route}
    ):

        with patch.dict(
            os.environ,
            {"MAX_RETRIES": "3"}
        ):

            calculator = build_calculator(
                providers={
                    "openai": DummyProvider()
                }
            )

            request = build_request(
                model="test-retries",
                content="Hello",
                max_tokens=100
            )

            result = calculator.calculate(request)

            single_attempt = CostCalculator.calculate(
                model="gpt-4o-mini",
                input_tokens=5,
                output_tokens=100
            )

            expected = single_attempt * Decimal("4")

            assert result == expected

    print("Test 9: Retry exposure calculation: PASS")


# --------------------------------------------------
# Test 10: Fallback exposure calculation
# --------------------------------------------------

def test_fallback_exposure():

    temporary_route = {
        "primary": {
            "provider": "openai",
            "model": "gpt-4o-mini"
        },
        "fallbacks": [
            {
                "provider": "mock",
                "model": "mock-model"
            }
        ]
    }

    with patch.dict(
        ROUTING_CONFIG,
        {"test-fallback": temporary_route}
    ):

        calculator = build_calculator(
            providers={
                "openai": DummyProvider(),
                "mock": DummyProvider()
            }
        )

        request = build_request(
            model="test-fallback",
            content="Hello",
            max_tokens=100
        )

        result = calculator.calculate(request)

        openai_cost = CostCalculator.calculate(
            model="gpt-4o-mini",
            input_tokens=5,
            output_tokens=100
        )

        mock_cost = CostCalculator.calculate(
            model="mock-model",
            input_tokens=5,
            output_tokens=100
        )

        expected = (
            openai_cost + mock_cost
        ) * Decimal(calculator.max_retries + 1)

        assert result == expected

    print("Test 10: Fallback exposure calculation: PASS")


# --------------------------------------------------
# Test 11: Input limit boundary
# --------------------------------------------------

def test_input_limit_boundary():

    calculator = build_calculator()

    request = build_request(
        model="local-chat",
        content="A" * calculator.max_input_chars
    )

    result = calculator.calculate(request)

    assert result == Decimal("0.00000000")

    print("Test 11: Input limit boundary: PASS")


# --------------------------------------------------
# Test 12: Output limit boundary
# --------------------------------------------------

def test_output_limit_boundary():

    calculator = build_calculator()

    request = build_request(
        model="local-chat",
        max_tokens=calculator.max_output_tokens
    )

    result = calculator.calculate(request)

    assert result == Decimal("0.00000000")

    print("Test 12: Output limit boundary: PASS")


# --------------------------------------------------
# Test 13: Invalid retry configuration
# --------------------------------------------------

def test_invalid_retry_configuration():

    with patch.dict(
        os.environ,
        {"MAX_RETRIES": "6"}
    ):

        expect_value_error(
            lambda: build_calculator(),
            "MAX_RETRIES"
        )

    print("Test 13: Invalid retry configuration: PASS")


# --------------------------------------------------
# Test 14: Invalid input configuration
# --------------------------------------------------

def test_invalid_input_configuration():

    with patch.dict(
        os.environ,
        {"BUDGET_MAX_INPUT_CHARS": "0"}
    ):

        expect_value_error(
            lambda: build_calculator(),
            "BUDGET_MAX_INPUT_CHARS"
        )

    print("Test 14: Invalid input configuration: PASS")


# --------------------------------------------------
# Test 15: Invalid output configuration
# --------------------------------------------------

def test_invalid_output_configuration():

    with patch.dict(
        os.environ,
        {"BUDGET_MAX_OUTPUT_TOKENS": "0"}
    ):

        expect_value_error(
            lambda: build_calculator(),
            "BUDGET_MAX_OUTPUT_TOKENS"
        )

    print("Test 15: Invalid output configuration: PASS")


# --------------------------------------------------
# Run all tests
# --------------------------------------------------

def main():

    print("\nStarting Budget Reservation Calculator Tests\n")

    test_zero_cost_route()
    test_unpriced_fallback()
    test_input_character_limit()
    test_output_token_limit()
    test_zero_output_tokens()
    test_unknown_logical_model()
    test_no_registered_providers()
    test_priced_model_calculation()
    test_retry_exposure()
    test_fallback_exposure()
    test_input_limit_boundary()
    test_output_limit_boundary()
    test_invalid_retry_configuration()
    test_invalid_input_configuration()
    test_invalid_output_configuration()

    print("\nAll 15 reservation calculator tests passed!")


if __name__ == "__main__":
    main()