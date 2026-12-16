from pathlib import Path

from redis.asyncio import Redis

from app.models.team_schemas import Team

from redis.exceptions import RedisError
from app.core.exceptions import RateLimiterUnavailableError


LUA_SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent
    / "core"
    / "token_bucket.lua"
)


class RateLimiter:

    def __init__(self, redis_client: Redis):
        self.redis = redis_client
        self.script = LUA_SCRIPT_PATH.read_text(
            encoding="utf-8"
        )

    async def allow_request(self, team: Team) -> tuple[bool, int]:

        capacity = team.rate_limit
        refill_rate = capacity / 60.0

        redis_key = f"rate_limit:{team.team_id}"

        try:
            result = await self.redis.eval(
                self.script,
                1,
                redis_key,
                capacity,
                refill_rate
            )

        except RedisError as error:
            raise RateLimiterUnavailableError(
                "Rate limiting service unavailable"
            ) from error

        allowed = bool(int(result[0]))
        remaining = int(result[1])

        return allowed, remaining