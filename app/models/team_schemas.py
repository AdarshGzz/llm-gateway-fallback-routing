from pydantic import BaseModel, Field


class Team(BaseModel):
    team_id: str
    name: str
    rate_limit: int = Field(gt=0)
