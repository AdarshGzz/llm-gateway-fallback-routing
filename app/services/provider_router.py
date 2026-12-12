from app.core.routing_config import ROUTING_CONFIG
from app.providers.base import BaseLLMProvider

class ProviderRouter:
    def __init__(self, providers:dict[str,BaseLLMProvider]):
        self.providers = providers

    def resolve(self, logical_model: str):

        route = ROUTING_CONFIG.get(logical_model)

        if route is None:
            raise ValueError(
                f"Unknown logical model: {logical_model}"
            )

        provider_name = route["provider"]
        actual_model = route["model"]
        
        provider = self.providers.get(provider_name)

        if provider is None:
            raise ValueError(
                f"Provider '{provider_name}' is not registered"
            )

        return provider, actual_model