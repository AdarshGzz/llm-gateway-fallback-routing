import asyncio
from decimal import Decimal

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.models.database_models import TeamDB


TEAMS = [
    {
        "id": "team_alpha",
        "name": "Team Alpha",
        "monthly_budget_usd": Decimal("50.000000")
    },
    {
        "id": "team_beta",
        "name": "Team Beta",
        "monthly_budget_usd": Decimal("100.000000")
    }
]


async def main():

    try:
        async with AsyncSessionLocal() as session:

            async with session.begin():

                for team_data in TEAMS:

                    result = await session.execute(
                        select(TeamDB).where(
                            TeamDB.id == team_data["id"]
                        )
                    )

                    existing_team = result.scalar_one_or_none()

                    if existing_team is None:

                        session.add(
                            TeamDB(**team_data)
                        )

                        print(
                            f"Created team: {team_data['id']}"
                        )

                    else:
                        print(
                            f"Team already exists: {team_data['id']}"
                        )

        print("Team seeding completed successfully")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())