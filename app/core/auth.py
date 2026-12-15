import os
import secrets

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from app.models.team_schemas import Team

from dotenv import load_dotenv

load_dotenv()


api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False
)


def get_authenticated_team(
    api_key: str | None = Security(api_key_header)
) -> Team:

    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Missing API key"
        )

    teams = [
        (
            os.getenv("TEAM_ALPHA_API_KEY"),
            Team(
                team_id="team_alpha",
                name="Team Alpha",
                rate_limit=20
            )
        ),
        (
            os.getenv("TEAM_BETA_API_KEY"),
            Team(
                team_id="team_beta",
                name="Team Beta",
                rate_limit=50
            )
        )
    ]

    for configured_key, team in teams:

        if configured_key and secrets.compare_digest(
            api_key,
            configured_key
        ):
            return team

    raise HTTPException(
        status_code=401,
        detail="Invalid API key"
    )