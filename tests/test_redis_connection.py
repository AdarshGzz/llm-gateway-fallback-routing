import asyncio

from app.core.redis_client import create_redis_client


async def main():
    client = create_redis_client()

    try:
        result = await client.ping()

        assert result is True

        print("Redis async connection: PASS")

    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())