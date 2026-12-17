class ProviderError(Exception):
    """Base exception for all LLM provider errors."""

    pass


class ProviderConnectionError(ProviderError):
    """Raised when a provider cannot be reached."""

    pass


class ProviderTimeoutError(ProviderError):
    """Raised when a provider request times out."""

    pass


class ProviderRateLimitError(ProviderError):
    """Raised when a provider returns HTTP 429."""

    pass


class ProviderUnavailableError(ProviderError):
    """Raised when a provider is temporarily unavailable."""

    pass


class ProviderInvalidRequestError(ProviderError):
    """Raised when a provider rejects an invalid request."""

    pass


class ProviderAuthenticationError(ProviderError):
    """Raised when provider authentication fails."""

    pass


class ProviderPermissionError(ProviderError):
    """Raised when provider access is denied."""

    pass


class RateLimiterUnavailableError(Exception):
    """Raised when Redis rate limiting is unavailable."""
    pass


class BudgetError(Exception):
    """Base exception for budget-related errors."""
    pass


class BudgetExceededError(BudgetError):
    """Raised when a team has insufficient available budget."""
    pass


class BudgetNotFoundError(BudgetError):
    """Raised when a team has no budget period configured."""
    pass