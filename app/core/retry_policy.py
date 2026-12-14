def calculate_backoff(
    retry_number: int,
    base_delay: float,
    max_delay: float
) -> float:

    if retry_number < 1:
        raise ValueError(
            "retry_number must be at least 1"
        )

    return min(
        base_delay * (2 ** (retry_number - 1)),
        max_delay
    )