import httpx

from app.models.health_schemas import (
    HealthStatus,
    ProviderHealth,
    ProvidersHealthResponse
)


class HealthService:

    def __init__(self, providers: dict):
        self.providers = providers

    async def check_ollama(self, provider) -> ProviderHealth:

        try:
            response = await provider.client.get(
                "/api/tags",
                timeout=3.0
            )

            response.raise_for_status()

            return ProviderHealth(
                provider="ollama",
                status=HealthStatus.HEALTHY,
                detail="Ollama API reachable"
            )

        except (httpx.RequestError, httpx.HTTPStatusError):

            return ProviderHealth(
                provider="ollama",
                status=HealthStatus.UNHEALTHY,
                detail="Ollama API unreachable or returned an error"
            )

    async def check_all(self) -> ProvidersHealthResponse:

        results = []

        for name, provider in self.providers.items():

            if name == "mock":

                results.append(
                    ProviderHealth(
                        provider="mock",
                        status=HealthStatus.HEALTHY,
                        detail="Local mock provider"
                    )
                )

            elif name == "ollama":

                results.append(
                    await self.check_ollama(provider)
                )

            elif name in ("openai", "anthropic"):

                results.append(
                    ProviderHealth(
                        provider=name,
                        status=HealthStatus.UNKNOWN,
                        detail="Health not actively verified"
                    )
                )

            else:

                results.append(
                    ProviderHealth(
                        provider=name,
                        status=HealthStatus.UNKNOWN,
                        detail="No health check configured"
                    )
                )

        return ProvidersHealthResponse(
            providers=results
        )