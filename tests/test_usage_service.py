import asyncio
import uuid

from decimal import Decimal

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.models.database_models import UsageRecordDB
from app.services.usage_service import UsageService


async def test_usage_persistence():

    request_id = f"test-usage-{uuid.uuid4()}"

    try:
        async with AsyncSessionLocal() as session:

            # Start a transaction
            transaction = await session.begin()

            try:
                usage_service = UsageService(session)

                # Insert synthetic usage
                usage = await usage_service.record_usage(
                    request_id=request_id,
                    team_id="team_alpha",
                    provider="openai",
                    model="gpt-4o-mini",
                    input_tokens=100,
                    output_tokens=50,
                    estimated_cost_usd=Decimal("0.000030")
                )

                assert usage.id is not None

                # Read the inserted record
                result = await session.execute(
                    select(UsageRecordDB).where(
                        UsageRecordDB.request_id == request_id
                    )
                )

                saved_usage = result.scalar_one()

                assert saved_usage.team_id == "team_alpha"
                assert saved_usage.provider == "openai"
                assert saved_usage.model == "gpt-4o-mini"
                assert saved_usage.input_tokens == 100
                assert saved_usage.output_tokens == 50
                assert saved_usage.estimated_cost_usd == Decimal(
                    "0.000030"
                )

                print("Test 1: Usage record inserted: PASS")
                print("Test 2: Usage values verified: PASS")

            finally:
                # Roll back test data
                await transaction.rollback()

        # Verify rollback in a new session
        async with AsyncSessionLocal() as session:

            result = await session.execute(
                select(UsageRecordDB).where(
                    UsageRecordDB.request_id == request_id
                )
            )

            assert result.scalar_one_or_none() is None

            print("Test 3: Transaction rollback: PASS")
            print("Test 4: No test data persisted: PASS")

    finally:
        await engine.dispose()


async def main():

    print("\nStarting UsageService Tests\n")

    await test_usage_persistence()

    print("\nAll 4 usage persistence checks passed!")


if __name__ == "__main__":
    asyncio.run(main())