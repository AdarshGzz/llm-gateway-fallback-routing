import asyncio

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.models.database_models import TeamDB, BudgetPeriodDB


async def main():

    period_start = date.today().replace(day=1)

    try:
        async with AsyncSessionLocal() as session:

            async with session.begin():

                result = await session.execute(
                    select(TeamDB)
                )

                teams = result.scalars().all()

                for team in teams:

                    existing = await session.execute(
                        select(BudgetPeriodDB).where(
                            BudgetPeriodDB.team_id == team.id,
                            BudgetPeriodDB.period_start == period_start
                        )
                    )

                    if existing.scalar_one_or_none() is not None:
                        print(f"Budget period already exists: {team.id}")
                        continue

                    session.add(
                        BudgetPeriodDB(
                            team_id=team.id,
                            period_start=period_start,
                            budget_usd=team.monthly_budget_usd,
                            spent_usd=Decimal("0.000000"),
                            reserved_usd=Decimal("0.000000")
                        )
                    )

                    print(f"Created budget period: {team.id}")

        print("Monthly budget initialization completed")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())