from decimal import Decimal

from app.services.cost_calculator import CostCalculator


def test_normal_cost():

    cost = CostCalculator.calculate(
        "gpt-4o-mini",
        1000,
        500
    )

    assert cost == Decimal("0.00045000")

    print("Test 1: Normal cost calculation: PASS")


def test_zero_tokens():

    cost = CostCalculator.calculate(
        "gpt-4o-mini",
        0,
        0
    )

    assert cost == Decimal("0.00000000")

    print("Test 2: Zero tokens: PASS")


def test_mock_model():

    cost = CostCalculator.calculate(
        "mock-model",
        1000,
        500
    )

    assert cost == Decimal("0.00000000")

    print("Test 3: Mock model cost: PASS")


def test_negative_tokens():

    try:
        CostCalculator.calculate(
            "gpt-4o-mini",
            -10,
            100
        )

    except ValueError:
        print("Test 4: Negative tokens rejected: PASS")

    else:
        raise AssertionError(
            "Expected ValueError for negative tokens"
        )


def test_unknown_model():

    try:
        CostCalculator.calculate(
            "unknown-model",
            100,
            50
        )

    except ValueError:
        print("Test 5: Unknown model rejected: PASS")

    else:
        raise AssertionError(
            "Expected ValueError for unknown model"
        )


def test_rounding():

    cost = CostCalculator.calculate(
        "gpt-4o-mini",
        1,
        1
    )

    assert cost == Decimal("0.00000075")

    print("Test 6: Cost rounding: PASS")


def main():

    print("\nStarting CostCalculator Tests\n")

    test_normal_cost()
    test_zero_tokens()
    test_mock_model()
    test_negative_tokens()
    test_unknown_model()
    test_rounding()

    print("\nAll 6 cost calculation tests passed!")


if __name__ == "__main__":
    main()
    