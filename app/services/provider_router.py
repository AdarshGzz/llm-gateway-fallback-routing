from app.core.routing_config import ROUTING_CONFIG
from app.providers.base import BaseLLMProvider


class ProviderRouter:

    def __init__(
        self,
        providers: dict[str, BaseLLMProvider]
    ):
        self.providers = providers

    def resolve(self, logical_model: str):

        route = ROUTING_CONFIG.get(logical_model)

        if route is None:
            raise ValueError(
                f"Unknown logical model: {logical_model}"
            )

        # Primary provider followed by configured fallbacks
        candidates = [
            route["primary"],
            *route.get("fallbacks", [])
        ]

        resolved_providers = []

        for candidate in candidates:

            provider_name = candidate["provider"]
            actual_model = candidate["model"]

            provider = self.providers.get(provider_name)

            # Skip unregistered providers
            if provider is None:
                continue

            resolved_providers.append(
                (
                    provider_name,
                    provider,
                    actual_model
                )
            )

        if not resolved_providers:
            raise ValueError(
                f"No registered providers for model: {logical_model}"
            )

        return resolved_providers