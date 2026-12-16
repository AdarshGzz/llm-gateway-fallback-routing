import asyncio

from app.core.database import engine
from app.models.database_models import Base


async def main():

    try:
        async with engine.begin() as connection:

            await connection.run_sync(
                Base.metadata.create_all
            )

        print("PostgreSQL tables created successfully")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
