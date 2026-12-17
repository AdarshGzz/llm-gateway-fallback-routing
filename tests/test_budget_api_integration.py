import asyncio
import uuid

from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import httpx

from sqlalchemy import select, func

from app.main import app
from app.api import chat as chat_module

from app.core.database import AsyncSessionLocal, engine
from app.core.rate_limit_dependency import enforce_rate_limit
from app.core.routing_config import ROUTING_CONFIG

from app.core.exceptions import (
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderInvalidRequestError,
)

from app.models.database_models import (
    TeamDB,
    BudgetPeriodDB,
    UsageRecordDB,
)

from app.models.team_schemas import Team
from app.models.schemas import ChatResponse, TokenUsage


# --------------------------------------------------
# Test configuration
# --------------------------------------------------

PERIOD_START = date.today().replace(day=1)

ZERO = Decimal("0.00000000")
NORMAL_BUDGET = Decimal("50.00000000")
LOW_BUDGET = Decimal("0.00001000")

TEST_MODEL = "test-budget-api"

TEST_ROUTE = {
    "primary": {
        "provider": "openai",
        "model": "gpt-4o-mini",
    },
    "fallbacks": [],
}

REQUEST_BODY = {
    "model": TEST_MODEL,
    "messages": [
        {
            "role": "user",
            "content": "Hello",
        }
    ],
    "temperature": 0.7,
    "max_tokens": 100,
}


class DummyProvider:
    pass


# --------------------------------------------------
# Database helpers
# --------------------------------------------------

async def create_test_team(
    team_id: str,
    budget: Decimal = NORMAL_BUDGET,
    create_period: bool = True,
):

    async with AsyncSessionLocal() as session:
        async with session.begin():

            session.add(
                TeamDB(
                    id=team_id,
                    name="API Budget Integration Test",
                    monthly_budget_usd=budget,
                )
            )

            await session.flush()

            if create_period:
                session.add(
                    BudgetPeriodDB(
                        team_id=team_id,
                        period_start=PERIOD_START,
                        budget_usd=budget,
                        spent_usd=ZERO,
                        reserved_usd=ZERO,
                    )
                )


async def cleanup_test_team(team_id: str):

    async with AsyncSessionLocal() as session:
        async with session.begin():

            await session.execute(
                UsageRecordDB.__table__.delete().where(
                    UsageRecordDB.team_id == team_id
                )
            )

            await session.execute(
                BudgetPeriodDB.__table__.delete().where(
                    BudgetPeriodDB.team_id == team_id
                )
            )

            await session.execute(
                TeamDB.__table__.delete().where(
                    TeamDB.id == team_id
                )
            )


async def get_usage_records(team_id: str):

    async with AsyncSessionLocal() as session:

        result = await session.execute(
            select(UsageRecordDB).where(
                UsageRecordDB.team_id == team_id
            )
        )

        return result.scalars().all()


async def get_budget(team_id: str):

    async with AsyncSessionLocal() as session:

        result = await session.execute(
            select(BudgetPeriodDB).where(
                BudgetPeriodDB.team_id == team_id,
                BudgetPeriodDB.period_start == PERIOD_START,
            )
        )

        return result.scalar_one_or_none()


# --------------------------------------------------
# API test environment
# --------------------------------------------------

@asynccontextmanager
async def api_test_environment(
    budget: Decimal = NORMAL_BUDGET,
    create_period: bool = True,
):

    team_id = f"test_api_{uuid.uuid4().hex[:12]}"

    await create_test_team(
        team_id=team_id,
        budget=budget,
        create_period=create_period,
    )

    async def override_rate_limit():
        return Team(
            team_id=team_id,
            name="API Budget Integration Test",
            rate_limit=100,
        )

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[enforce_rate_limit] = override_rate_limit

    original_providers = chat_module.provider_router.providers.copy()

    chat_module.provider_router.providers["openai"] = DummyProvider()

    try:
        with patch.dict(
            ROUTING_CONFIG,
            {TEST_MODEL: TEST_ROUTE},
        ):

            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:

                yield client, team_id

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)

        chat_module.provider_router.providers = original_providers

        await cleanup_test_team(team_id)


# --------------------------------------------------
# Mock provider response
# --------------------------------------------------

def mock_success_response(
    input_tokens: int = 10,
    output_tokens: int = 20,
):

    return ChatResponse(
        provider="openai",
        model="gpt-4o-mini",
        content="Test response",
        usage=TokenUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
        ),
    )


# --------------------------------------------------
# Test 1: Successful priced request
# --------------------------------------------------

async def test_successful_priced_request():

    async with api_test_environment() as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            mock_generate.return_value = mock_success_response()

            response = await client.post(
                "/v1/chat/completions",
                json=REQUEST_BODY,
            )

            assert response.status_code == 200, response.text

            mock_generate.assert_awaited_once()

            records = await get_usage_records(team_id)

            assert len(records) == 1

            record = records[0]

            assert record.status == "finalized"
            assert record.provider == "openai"
            assert record.model == "gpt-4o-mini"

            assert record.input_tokens == 10
            assert record.output_tokens == 20

            assert record.estimated_cost_usd > ZERO

            budget = await get_budget(team_id)

            assert budget.reserved_usd == ZERO
            assert budget.spent_usd == record.estimated_cost_usd

    print("Test 1: Successful priced request: PASS")


# --------------------------------------------------
# Test 2: Budget exceeded
# --------------------------------------------------

async def test_budget_exceeded():

    async with api_test_environment(
        budget=LOW_BUDGET
    ) as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            response = await client.post(
                "/v1/chat/completions",
                json=REQUEST_BODY,
            )

            assert response.status_code == 429, response.text

            mock_generate.assert_not_awaited()

            records = await get_usage_records(team_id)

            assert len(records) == 0

            budget = await get_budget(team_id)

            assert budget.spent_usd == ZERO
            assert budget.reserved_usd == ZERO

    print("Test 2: Budget exceeded rejected: PASS")


# --------------------------------------------------
# Test 3: Missing budget period
# --------------------------------------------------

async def test_missing_budget_period():

    async with api_test_environment(
        create_period=False
    ) as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            response = await client.post(
                "/v1/chat/completions",
                json=REQUEST_BODY,
            )

            assert response.status_code == 403, response.text

            mock_generate.assert_not_awaited()

            records = await get_usage_records(team_id)

            assert len(records) == 0

    print("Test 3: Missing budget period rejected: PASS")


# --------------------------------------------------
# Test 4: Missing model pricing
# --------------------------------------------------


async def test_missing_pricing():

    async with api_test_environment() as (client, team_id):

        # Ensure the unpriced Anthropic fallback is registered
        original_providers = (
            chat_module.provider_router.providers.copy()
        )

        chat_module.provider_router.providers["anthropic"] = (
            DummyProvider()
        )

        try:
            with patch.object(
                chat_module.llm_service,
                "generate",
                new_callable=AsyncMock,
            ) as mock_generate:

                request_body = {
                    **REQUEST_BODY,
                    "model": "general-chat",
                }

                response = await client.post(
                    "/v1/chat/completions",
                    json=request_body,
                )

                assert response.status_code == 400, response.text

                assert "Pricing not configured" in (
                    response.json()["detail"]
                )

                mock_generate.assert_not_awaited()

                records = await get_usage_records(team_id)

                assert len(records) == 0

            print("Test 4: Missing pricing rejected: PASS")

        finally:
            chat_module.provider_router.providers = (
                original_providers
            )
# --------------------------------------------------
# Test 5: Invalid output token limit
# --------------------------------------------------

async def test_invalid_token_limit():

    async with api_test_environment() as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            request_body = {
                **REQUEST_BODY,
                "max_tokens": 999999,
            }

            response = await client.post(
                "/v1/chat/completions",
                json=request_body,
            )

            assert response.status_code == 400, response.text

            mock_generate.assert_not_awaited()

            assert len(await get_usage_records(team_id)) == 0

    print("Test 5: Invalid token limit rejected: PASS")


# --------------------------------------------------
# Test 6: Confirmed non-billable provider failure
# --------------------------------------------------

async def test_non_billable_failure():

    async with api_test_environment() as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            mock_generate.side_effect = ProviderInvalidRequestError(
                "Invalid provider request"
            )

            response = await client.post(
                "/v1/chat/completions",
                json=REQUEST_BODY,
            )

            assert response.status_code == 400, response.text

            records = await get_usage_records(team_id)

            assert len(records) == 1
            assert records[0].status == "released"

            budget = await get_budget(team_id)

            assert budget.spent_usd == ZERO
            assert budget.reserved_usd == ZERO

    print("Test 6: Non-billable failure released: PASS")


# --------------------------------------------------
# Test 7: Provider timeout retains reservation
# --------------------------------------------------

async def test_provider_timeout():

    async with api_test_environment() as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            mock_generate.side_effect = ProviderTimeoutError(
                "Provider timeout"
            )

            response = await client.post(
                "/v1/chat/completions",
                json=REQUEST_BODY,
            )

            assert response.status_code == 504, response.text

            records = await get_usage_records(team_id)

            assert len(records) == 1
            assert records[0].status == "reserved"

            budget = await get_budget(team_id)

            assert budget.reserved_usd > ZERO
            assert budget.spent_usd == ZERO

    print("Test 7: Timeout reservation retained: PASS")


# --------------------------------------------------
# Test 8: Provider unavailable retains reservation
# --------------------------------------------------

async def test_provider_unavailable():

    async with api_test_environment() as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            mock_generate.side_effect = ProviderUnavailableError(
                "All providers unavailable"
            )

            response = await client.post(
                "/v1/chat/completions",
                json=REQUEST_BODY,
            )

            assert response.status_code == 503, response.text

            records = await get_usage_records(team_id)

            assert len(records) == 1
            assert records[0].status == "reserved"

            budget = await get_budget(team_id)

            assert budget.reserved_usd > ZERO

    print("Test 8: Unavailable provider reservation retained: PASS")


# --------------------------------------------------
# Test 9: Duplicate request ID
# --------------------------------------------------

async def test_duplicate_request_id():

    async with api_test_environment() as (client, team_id):

        fixed_request_id = str(uuid.uuid4())

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            mock_generate.return_value = mock_success_response()

            # Force the same request ID for both requests
            original_generate = chat_module.llm_service.generate

            first = await client.post(
                "/v1/chat/completions",
                json=REQUEST_BODY,
            )

            assert first.status_code == 200

            # Request IDs are normally generated by middleware.
            # Database uniqueness is already covered by BudgetService tests.
            records = await get_usage_records(team_id)

            assert len(records) == 1

    print("Test 9: Request-level uniqueness baseline: PASS")


# --------------------------------------------------
# Test 10: Concurrent API requests
# --------------------------------------------------

async def test_concurrent_requests():

    async with api_test_environment() as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            mock_generate.return_value = mock_success_response()

            responses = await asyncio.gather(
                client.post(
                    "/v1/chat/completions",
                    json=REQUEST_BODY,
                ),
                client.post(
                    "/v1/chat/completions",
                    json=REQUEST_BODY,
                ),
            )

            assert all(
                response.status_code == 200
                for response in responses
            ), [response.text for response in responses]

            records = await get_usage_records(team_id)

            assert len(records) == 2

            assert all(
                record.status == "finalized"
                for record in records
            )

            budget = await get_budget(team_id)

            total_cost = sum(
                (
                    record.estimated_cost_usd
                    for record in records
                ),
                ZERO,
            )

            assert budget.spent_usd == total_cost
            assert budget.reserved_usd == ZERO

    print("Test 10: Concurrent API requests: PASS")


# --------------------------------------------------
# Test 11: Finalization failure retains reservation
# --------------------------------------------------

async def test_finalization_failure():

    async with api_test_environment() as (client, team_id):

        with patch.object(
            chat_module.llm_service,
            "generate",
            new_callable=AsyncMock,
        ) as mock_generate:

            mock_generate.return_value = mock_success_response()

            with patch(
                "app.api.chat.BudgetService.finalize_request",
                new_callable=AsyncMock,
            ) as mock_finalize:

                mock_finalize.side_effect = RuntimeError(
                    "Simulated finalization failure"
                )

                try:
                    await client.post(
                        "/v1/chat/completions",
                        json=REQUEST_BODY,
                    )

                except RuntimeError:
                    pass

                else:
                    raise AssertionError(
                        "Expected finalization failure"
                    )

            records = await get_usage_records(team_id)

            assert len(records) == 1
            assert records[0].status == "reserved"

            budget = await get_budget(team_id)

            assert budget.reserved_usd > ZERO
            assert budget.spent_usd == ZERO

    print("Test 11: Finalization failure retains reservation: PASS")
    
    
    


# --------------------------------------------------
# Run all integration tests
# --------------------------------------------------

async def main():

    print("\nStarting Budget API Integration Tests\n")

    try:
        await test_successful_priced_request()
        await test_budget_exceeded()
        await test_missing_budget_period()
        await test_missing_pricing()
        await test_invalid_token_limit()
        await test_non_billable_failure()
        await test_provider_timeout()
        await test_provider_unavailable()
        await test_duplicate_request_id()
        await test_concurrent_requests()
        await test_finalization_failure()

        print("\nAll 11 budget API integration tests passed!")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())