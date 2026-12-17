import logging

from datetime import date

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Depends,
)

from app.models.schemas import ChatRequest, ChatResponse
from app.models.team_schemas import Team

from app.core.provider_registry import create_provider_registry
from app.core.rate_limit_dependency import enforce_rate_limit
from app.core.database import AsyncSessionLocal

from app.core.exceptions import (
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderInvalidRequestError,
    ProviderAuthenticationError,
    ProviderPermissionError,
    BudgetExceededError,
    BudgetNotFoundError,
)

from app.services.provider_router import ProviderRouter
from app.services.llm_service import LLMService
from app.services.budget_service import BudgetService
from app.services.cost_calculator import CostCalculator

from app.services.budget_reservation_calculator import (
    BudgetReservationCalculator,
)

from app.observability.metrics import (
    GATEWAY_TOKENS,
    GATEWAY_COST,
)


logger = logging.getLogger(__name__)

router = APIRouter()

providers = create_provider_registry()

provider_router = ProviderRouter(providers)

llm_service = LLMService(provider_router)

reservation_calculator = BudgetReservationCalculator(
    provider_router
)


@router.post(
    "/chat/completions",
    response_model=ChatResponse,
)
async def chat_completion(
    request: ChatRequest,
    http_request: Request,
    team: Team = Depends(enforce_rate_limit),
):

    request_id = http_request.state.request_id
    team_id = team.team_id

    # First day of the current monthly budget period
    today = date.today()
    period_start = today.replace(day=1)

    # --------------------------------------------------
    # Step 1: Calculate reservation amount
    # --------------------------------------------------

    try:
        reservation_amount = reservation_calculator.calculate(
            request
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    # --------------------------------------------------
    # Step 2: Reserve budget and commit
    # --------------------------------------------------

    try:
        async with AsyncSessionLocal() as session:

            async with session.begin():

                budget_service = BudgetService(session)

                await budget_service.reserve_request(
                    request_id=request_id,
                    team_id=team_id,
                    amount=reservation_amount,
                    period_start=period_start,
                )

    except BudgetExceededError as error:
        raise HTTPException(
            status_code=429,
            detail="Monthly team budget exceeded",
        ) from error

    except BudgetNotFoundError as error:
        raise HTTPException(
            status_code=403,
            detail="Monthly budget is not configured",
        ) from error

    # --------------------------------------------------
    # Step 3: Execute LLM request
    # No database transaction is open here
    # --------------------------------------------------

    try:
        response = await llm_service.generate(
            request,
            request_id=request_id,
        )

    except ProviderInvalidRequestError as error:

        # Invalid request is treated as non-billable
        async with AsyncSessionLocal() as session:
            async with session.begin():

                await BudgetService(session).release_request(
                    request_id
                )

        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except ProviderAuthenticationError as error:

        # Provider authentication failed
        async with AsyncSessionLocal() as session:
            async with session.begin():

                await BudgetService(session).release_request(
                    request_id
                )

        raise HTTPException(
            status_code=502,
            detail="Upstream provider authentication failed",
        ) from error

    except ProviderPermissionError as error:

        # Provider permission failure
        async with AsyncSessionLocal() as session:
            async with session.begin():

                await BudgetService(session).release_request(
                    request_id
                )

        raise HTTPException(
            status_code=502,
            detail="Upstream provider access denied",
        ) from error

    except ProviderTimeoutError as error:

        # Billing outcome may be uncertain
        logger.warning(
            "budget_reservation_retained",
            extra={
                "request_id": request_id,
                "team_id": team_id,
                "reason": "provider_timeout",
            },
        )

        raise HTTPException(
            status_code=504,
            detail="Gateway request deadline exceeded",
        ) from error

    except ProviderUnavailableError as error:

        # Previous provider attempts may have incurred charges
        logger.warning(
            "budget_reservation_retained",
            extra={
                "request_id": request_id,
                "team_id": team_id,
                "reason": "provider_unavailable",
            },
        )

        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    # --------------------------------------------------
    # Step 4: Calculate actual cost
    # --------------------------------------------------

    try:
        actual_cost = CostCalculator.calculate(
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )

    except ValueError as error:

        # Successful execution but missing pricing.
        # Retain reservation for reconciliation.
        logger.error(
            "budget_finalization_pricing_missing",
            extra={
                "request_id": request_id,
                "team_id": team_id,
                "provider": response.provider,
                "model": response.model,
            },
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to calculate provider usage cost",
        ) from error

    # --------------------------------------------------
    # Step 5: Finalize usage and spending
    # --------------------------------------------------

    async with AsyncSessionLocal() as session:

        async with session.begin():

            budget_service = BudgetService(session)

            await budget_service.finalize_request(
                request_id=request_id,
                actual_cost=actual_cost,
                provider=response.provider,
                model=response.model,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
            )

    # --------------------------------------------------
    # Step 6: Record Prometheus metrics
    # Only after successful database commit
    # --------------------------------------------------

    GATEWAY_TOKENS.labels(
        provider=response.provider,
        model=response.model,
        direction="input",
    ).inc(response.usage.input_tokens)

    GATEWAY_TOKENS.labels(
        provider=response.provider,
        model=response.model,
        direction="output",
    ).inc(response.usage.output_tokens)

    GATEWAY_COST.labels(
        provider=response.provider,
        model=response.model,
    ).inc(float(actual_cost))

    # --------------------------------------------------
    # Step 7: Structured success logging
    # --------------------------------------------------

    logger.info(
        "budget_request_finalized",
        extra={
            "request_id": request_id,
            "team_id": team_id,
            "provider": response.provider,
            "model": response.model,
            "reserved_usd": str(reservation_amount),
            "actual_cost_usd": str(actual_cost),
        },
    )

    return response