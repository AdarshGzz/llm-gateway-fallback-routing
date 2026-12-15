from enum import Enum

from pydantic import BaseModel


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class ProviderHealth(BaseModel):
    provider: str
    status: HealthStatus
    detail: str | None = None


class ProvidersHealthResponse(BaseModel):
    providers: list[ProviderHealth]