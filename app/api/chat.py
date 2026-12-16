from fastapi import APIRouter, HTTPException, Request, Depends
from app.models.schemas import ChatRequest,ChatResponse,TokenUsage

from app.core.provider_registry import create_provider_registry
from app.services.provider_router import ProviderRouter
from app.services.llm_service import LLMService

from app.core.exceptions import (
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderInvalidRequestError,
    ProviderAuthenticationError,
    ProviderPermissionError
)

from app.core.auth import get_authenticated_team
from app.models.team_schemas import Team

from app.core.rate_limit_dependency import enforce_rate_limit

router = APIRouter()

providers = create_provider_registry()

provider_router = ProviderRouter(providers)

llm_service = LLMService(provider_router)


@router.post("/chat/completions", response_model=ChatResponse)
async def chat_completion(
    request: ChatRequest,
    http_request: Request,
    team: Team = Depends(enforce_rate_limit)
):

    try:
        response = await llm_service.generate(
            request,
            request_id=http_request.state.request_id
        )
        return response

    except ProviderInvalidRequestError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except ProviderAuthenticationError as error:
        raise HTTPException(
            status_code=502,
            detail="Upstream provider authentication failed"
        ) from error

    except ProviderPermissionError as error:
        raise HTTPException(
            status_code=502,
            detail="Upstream provider access denied"
        ) from error

    except ProviderUnavailableError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error
        
    except ProviderTimeoutError as error:
        raise HTTPException(
            status_code=504,
            detail="Gateway request deadline exceeded"
        ) from error