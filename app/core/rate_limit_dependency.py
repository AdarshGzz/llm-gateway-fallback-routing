from fastapi import Depends, HTTPException

from app.core.auth import get_authenticated_team
from app.core.redis_client import create_redis_client
from app.core.exceptions import RateLimiterUnavailableError

from app.models.team_schemas import Team
from app.services.rate_limiter import RateLimiter


redis_client = create_redis_client()
rate_limiter = RateLimiter(redis_client)


async def enforce_rate_limit(
    team: Team = Depends(get_authenticated_team)
) -> Team:

    try:
        allowed, remaining = await rate_limiter.allow_request(team)

    except RateLimiterUnavailableError as error:
        raise HTTPException(
            status_code=503,
            detail="Rate limiting service unavailable"
        ) from error

    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Team rate limit exceeded"
        )

    return team