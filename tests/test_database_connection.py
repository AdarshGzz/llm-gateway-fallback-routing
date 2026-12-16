import asyncio

from sqlalchemy import text

from app.core.database import engine


async def main():

    try:
        async with engine.connect() as connection:

            result = await connection.execute(
                text("SELECT 1")
            )

            value = result.scalar_one()

            assert value == 1

            print("PostgreSQL async connection: PASS")
            print("SELECT 1 result:", value)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())