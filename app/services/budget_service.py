from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database_models import BudgetPeriodDB

from app.core.exceptions import (
    BudgetExceededError,
    BudgetNotFoundError
)

from app.models.database_models import UsageRecordDB
from sqlalchemy.exc import IntegrityError




class BudgetService:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def reserve(
        self,
        team_id: str,
        amount: Decimal,
        period_start: date
    ) -> Decimal:

        if not amount.is_finite() or amount <= 0:
            raise ValueError(
                "Reservation amount must be positive and finite"
            )

        # Lock the team's monthly budget row
        result = await self.session.execute(
            select(BudgetPeriodDB)
            .where(
                BudgetPeriodDB.team_id == team_id,
                BudgetPeriodDB.period_start == period_start
            )
            .with_for_update()
        )

        budget = result.scalar_one_or_none()

        if budget is None:
            raise BudgetNotFoundError(
                f"No budget period found for team: {team_id}"
            )

        available = (
            budget.budget_usd
            - budget.spent_usd
            - budget.reserved_usd
        )

        if amount > available:
            raise BudgetExceededError(
                "Insufficient remaining team budget"
            )

        budget.reserved_usd += amount

        await self.session.flush()

        return available - amount
    
    
        
    async def reserve_request(
        self,
        request_id: str,
        team_id: str,
        amount: Decimal,
        period_start: date
    ) -> Decimal:

        # Check for an existing request reservation
        result = await self.session.execute(
            select(UsageRecordDB).where(
                UsageRecordDB.request_id == request_id
            )
        )

        existing = result.scalar_one_or_none()

        if existing is not None:
            raise ValueError(
                f"Reservation already exists for request: {request_id}"
            )

        # Reserve the amount using the existing row-locking logic
        remaining = await self.reserve(
            team_id=team_id,
            amount=amount,
            period_start=period_start
        )

        # Create a request-level reservation record
        reservation = UsageRecordDB(
            request_id=request_id,
            team_id=team_id,
            period_start=period_start,
            provider="pending",
            model="pending",
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=Decimal("0.00000000"),
            reserved_amount_usd=amount,
            status="reserved"
        )

        self.session.add(reservation)

        await self.session.flush()

        return remaining
    
    
    async def finalize_request(
    self,
    request_id: str,
    actual_cost: Decimal,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int
) -> None:

        if not actual_cost.is_finite() or actual_cost < 0:
            raise ValueError("Actual cost must be finite and non-negative")

        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("Token counts cannot be negative")

        # Lock request record to prevent duplicate finalization
        result = await self.session.execute(
            select(UsageRecordDB)
            .where(UsageRecordDB.request_id == request_id)
            .with_for_update()
        )

        reservation = result.scalar_one_or_none()

        if reservation is None:
            raise ValueError(f"Reservation not found: {request_id}")

        if reservation.status == "finalized":
            return  # Already finalized, no duplicate charge

        if reservation.status != "reserved":
            raise ValueError(
                f"Cannot finalize reservation with status: {reservation.status}"
            )

        # Lock original monthly budget
        result = await self.session.execute(
            select(BudgetPeriodDB)
            .where(
                BudgetPeriodDB.team_id == reservation.team_id,
                BudgetPeriodDB.period_start == reservation.period_start
            )
            .with_for_update()
        )

        budget = result.scalar_one_or_none()

        if budget is None:
            raise BudgetNotFoundError(
                "Original budget period not found"
            )

        reserved_amount = reservation.reserved_amount_usd

        # Prevent inconsistent aggregate budget values
        if budget.reserved_usd < reserved_amount:
            raise ValueError("Budget reservation balance is inconsistent")

        budget.reserved_usd -= reserved_amount
        budget.spent_usd += actual_cost

        reservation.provider = provider
        reservation.model = model
        reservation.input_tokens = input_tokens
        reservation.output_tokens = output_tokens
        reservation.estimated_cost_usd = actual_cost
        reservation.status = "finalized"

        await self.session.flush()
        
        
        
        
    async def release_request(
    self,
    request_id: str
) -> None:

        # Lock request to prevent concurrent release/finalization
        result = await self.session.execute(
            select(UsageRecordDB)
            .where(UsageRecordDB.request_id == request_id)
            .with_for_update()
        )

        reservation = result.scalar_one_or_none()

        if reservation is None:
            raise ValueError(
                f"Reservation not found: {request_id}"
            )

        # Idempotent release
        if reservation.status == "released":
            return

        if reservation.status != "reserved":
            raise ValueError(
                f"Cannot release reservation with status: {reservation.status}"
            )

        # Lock original budget period
        result = await self.session.execute(
            select(BudgetPeriodDB)
            .where(
                BudgetPeriodDB.team_id == reservation.team_id,
                BudgetPeriodDB.period_start == reservation.period_start
            )
            .with_for_update()
        )

        budget = result.scalar_one_or_none()

        if budget is None:
            raise BudgetNotFoundError(
                "Original budget period not found"
            )

        reserved_amount = reservation.reserved_amount_usd

        if budget.reserved_usd < reserved_amount:
            raise ValueError(
                "Budget reservation balance is inconsistent"
            )

        # Return reserved funds
        budget.reserved_usd -= reserved_amount

        reservation.status = "released"

        await self.session.flush()
