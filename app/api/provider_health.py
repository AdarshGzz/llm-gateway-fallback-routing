from fastapi import APIRouter

from app.api.chat import providers

from app.services.health_service import HealthService
from app.models.health_schemas import ProvidersHealthResponse


router = APIRouter()

health_service = HealthService(providers)


@router.get(
    "/providers/health",
    response_model=ProvidersHealthResponse
)
async def get_provider_health():

    return await health_service.check_all()
