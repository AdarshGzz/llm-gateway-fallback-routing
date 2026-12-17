from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database_models import UsageRecordDB


class UsageService:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def record_usage(
        self,
        request_id: str,
        team_id: str,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        estimated_cost_usd: Decimal
    ) -> UsageRecordDB:

        usage = UsageRecordDB(
            request_id=request_id,
            team_id=team_id,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimated_cost_usd
        )

        self.session.add(usage)

        await self.session.flush()

        return usage