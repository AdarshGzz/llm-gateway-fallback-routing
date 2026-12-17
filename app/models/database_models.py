from sqlalchemy.orm import DeclarativeBase
from datetime import datetime, timezone, date
from decimal import Decimal

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

import uuid

from sqlalchemy import (
    String,
    Integer,
    Numeric,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Date
)


class Base(DeclarativeBase):
    pass



class TeamDB(Base):

    __tablename__ = "teams"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False
    )

    monthly_budget_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    
    
    
    
class UsageRecordDB(Base):

    __tablename__ = "usage_records"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4
    )

    request_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True
    )

    team_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("teams.id"),
        nullable=False,
        index=True
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    model: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    input_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    output_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    estimated_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 8),
        nullable=False
    )
    
    reserved_amount_usd: Mapped[Decimal] = mapped_column(
    Numeric(18, 8),
    nullable=False,
    default=Decimal("0")
    )
    
    period_start: Mapped[date | None] = mapped_column(
        Date,
        nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="reserved"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "input_tokens >= 0",
            name="ck_usage_input_tokens"
        ),
        CheckConstraint(
            "output_tokens >= 0",
            name="ck_usage_output_tokens"
        ),
        CheckConstraint(
            "estimated_cost_usd >= 0",
            name="ck_usage_cost"
        ),
        CheckConstraint(
            "reserved_amount_usd >= 0",
            name="ck_usage_reserved_amount"
        ),
        CheckConstraint(
            "status IN ('reserved', 'finalized', 'released')",
            name="ck_usage_status"
        )
    )
    
    
    
    
    
class BudgetPeriodDB(Base):

    __tablename__ = "budget_periods"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4
    )

    team_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("teams.id"),
        nullable=False,
        index=True
    )

    period_start: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    budget_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        nullable=False
    )

    spent_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        default=Decimal("0"),
        nullable=False
    )

    reserved_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        default=Decimal("0"),
        nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "team_id",
            "period_start",
            name="uq_team_budget_period"
        ),
        CheckConstraint(
            "budget_usd >= 0",
            name="ck_budget_amount"
        ),
        CheckConstraint(
            "spent_usd >= 0",
            name="ck_budget_spent"
        ),
        CheckConstraint(
            "reserved_usd >= 0",
            name="ck_budget_reserved"
        ),
    )
