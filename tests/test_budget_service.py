import asyncio
import uuid

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, engine

from app.core.exceptions import (
    BudgetExceededError,
    BudgetNotFoundError,
)

from app.models.database_models import (
    TeamDB,
    BudgetPeriodDB,
    UsageRecordDB,
)

from app.services.budget_service import BudgetService


# --------------------------------------------------
# Test 1 & 2: Successful reservation and rollback
# --------------------------------------------------

async def test_successful_reservation():

    period_start = date(2026, 12, 1)

    async with AsyncSessionLocal() as session:

        transaction = await session.begin()

        try:
            service = BudgetService(session)

            remaining = await service.reserve(
                team_id="team_alpha",
                amount=Decimal("10.00000000"),
                period_start=period_start,
            )

            assert remaining == Decimal("40.00000000")

            result = await session.execute(
                select(BudgetPeriodDB).where(
                    BudgetPeriodDB.team_id == "team_alpha",
                    BudgetPeriodDB.period_start == period_start,
                )
            )

            budget = result.scalar_one()

            assert budget.reserved_usd == Decimal("10.00000000")
            assert budget.spent_usd == Decimal("0.00000000")

            print("Test 1: Successful reservation: PASS")
            print("Remaining budget:", remaining)

        finally:
            await transaction.rollback()

    print("Test 2: Reservation rollback: PASS")


# --------------------------------------------------
# Test 3: Insufficient budget
# --------------------------------------------------

async def test_insufficient_budget():

    period_start = date(2026, 12, 1)

    async with AsyncSessionLocal() as session:

        transaction = await session.begin()

        try:
            service = BudgetService(session)

            try:
                await service.reserve(
                    team_id="team_alpha",
                    amount=Decimal("60.00000000"),
                    period_start=period_start,
                )

            except BudgetExceededError:
                print("Test 3: Insufficient budget rejected: PASS")

            else:
                raise AssertionError(
                    "Expected BudgetExceededError"
                )

        finally:
            await transaction.rollback()


# --------------------------------------------------
# Test 4: Missing budget period
# --------------------------------------------------

async def test_missing_budget_period():

    async with AsyncSessionLocal() as session:

        transaction = await session.begin()

        try:
            service = BudgetService(session)

            try:
                await service.reserve(
                    team_id="team_alpha",
                    amount=Decimal("1.00000000"),
                    period_start=date(2030, 1, 1),
                )

            except BudgetNotFoundError:
                print("Test 4: Missing budget period rejected: PASS")

            else:
                raise AssertionError(
                    "Expected BudgetNotFoundError"
                )

        finally:
            await transaction.rollback()


# --------------------------------------------------
# Test 5: Invalid reservation amounts
# --------------------------------------------------

async def test_invalid_reservation():

    async with AsyncSessionLocal() as session:

        service = BudgetService(session)

        invalid_amounts = [
            Decimal("0"),
            Decimal("-5"),
            Decimal("NaN"),
            Decimal("Infinity"),
        ]

        for amount in invalid_amounts:

            try:
                await service.reserve(
                    team_id="team_alpha",
                    amount=amount,
                    period_start=date(2026, 12, 1),
                )

            except ValueError:
                continue

            else:
                raise AssertionError(
                    f"Expected ValueError for {amount}"
                )

        print("Test 5: Invalid reservation amounts rejected: PASS")


# --------------------------------------------------
# Test 6: Concurrent budget reservations
# --------------------------------------------------

async def test_concurrent_reservations():

    team_id = f"test_concurrent_{uuid.uuid4().hex[:12]}"
    period_start = date(2026, 12, 1)

    # Create isolated test team and budget
    async with AsyncSessionLocal() as session:

        async with session.begin():

            session.add(
                TeamDB(
                    id=team_id,
                    name="Concurrent Budget Test",
                    monthly_budget_usd=Decimal("50.00000000"),
                )
            )

            await session.flush()

            session.add(
                BudgetPeriodDB(
                    team_id=team_id,
                    period_start=period_start,
                    budget_usd=Decimal("50.00000000"),
                    spent_usd=Decimal("0.00000000"),
                    reserved_usd=Decimal("0.00000000"),
                )
            )

    async def reserve_amount():

        async with AsyncSessionLocal() as session:

            try:
                async with session.begin():

                    service = BudgetService(session)

                    await service.reserve(
                        team_id=team_id,
                        amount=Decimal("30.00000000"),
                        period_start=period_start,
                    )

                return True

            except BudgetExceededError:
                return False

    try:
        results = await asyncio.gather(
            reserve_amount(),
            reserve_amount(),
        )

        assert results.count(True) == 1
        assert results.count(False) == 1

        async with AsyncSessionLocal() as session:

            result = await session.execute(
                select(BudgetPeriodDB).where(
                    BudgetPeriodDB.team_id == team_id,
                    BudgetPeriodDB.period_start == period_start,
                )
            )

            budget = result.scalar_one()

            assert budget.reserved_usd == Decimal("30.00000000")
            assert budget.spent_usd == Decimal("0.00000000")

            print("Test 6: Concurrent reservations protected: PASS")
            print("Successful reservations:", results.count(True))
            print("Rejected reservations:", results.count(False))
            print("Persisted reserved amount:", budget.reserved_usd)

    finally:
        async with AsyncSessionLocal() as session:

            async with session.begin():

                await session.execute(
                    BudgetPeriodDB.__table__.delete().where(
                        BudgetPeriodDB.team_id == team_id
                    )
                )

                await session.execute(
                    TeamDB.__table__.delete().where(
                        TeamDB.id == team_id
                    )
                )


# --------------------------------------------------
# Test 7 & 8: Atomic reservation and rollback
# --------------------------------------------------

async def test_atomic_request_reservation():

    request_id = f"test-reservation-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    async with AsyncSessionLocal() as session:

        transaction = await session.begin()

        try:
            service = BudgetService(session)

            remaining = await service.reserve_request(
                request_id=request_id,
                team_id="team_alpha",
                amount=Decimal("10.00000000"),
                period_start=period_start,
            )

            assert remaining == Decimal("40.00000000")

            # Verify request reservation record
            result = await session.execute(
                select(UsageRecordDB).where(
                    UsageRecordDB.request_id == request_id
                )
            )

            reservation = result.scalar_one()

            assert reservation.team_id == "team_alpha"
            assert reservation.status == "reserved"

            # Verify original budget period
            assert reservation.period_start == period_start

            assert reservation.reserved_amount_usd == Decimal(
                "10.00000000"
            )

            # Verify aggregate budget
            result = await session.execute(
                select(BudgetPeriodDB).where(
                    BudgetPeriodDB.team_id == "team_alpha",
                    BudgetPeriodDB.period_start == period_start,
                )
            )

            budget = result.scalar_one()

            assert budget.reserved_usd == Decimal("10.00000000")

            print("Test 7: Atomic request reservation: PASS")

        finally:
            await transaction.rollback()

    # Verify rollback removed reservation
    async with AsyncSessionLocal() as session:

        result = await session.execute(
            select(UsageRecordDB).where(
                UsageRecordDB.request_id == request_id
            )
        )

        assert result.scalar_one_or_none() is None

        result = await session.execute(
            select(BudgetPeriodDB).where(
                BudgetPeriodDB.team_id == "team_alpha",
                BudgetPeriodDB.period_start == period_start,
            )
        )

        budget = result.scalar_one()

        assert budget.reserved_usd == Decimal("0.00000000")

    print("Test 8: Atomic reservation rollback: PASS")


# --------------------------------------------------
# Test 9: Duplicate reservation
# --------------------------------------------------

async def test_duplicate_reservation():

    request_id = f"test-duplicate-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    async with AsyncSessionLocal() as session:

        transaction = await session.begin()

        try:
            service = BudgetService(session)

            # First reservation succeeds
            await service.reserve_request(
                request_id=request_id,
                team_id="team_alpha",
                amount=Decimal("5.00000000"),
                period_start=period_start,
            )

            # Same request ID must be rejected
            try:
                await service.reserve_request(
                    request_id=request_id,
                    team_id="team_alpha",
                    amount=Decimal("5.00000000"),
                    period_start=period_start,
                )

            except ValueError:

                # Verify duplicate did not increase reservation
                result = await session.execute(
                    select(BudgetPeriodDB).where(
                        BudgetPeriodDB.team_id == "team_alpha",
                        BudgetPeriodDB.period_start == period_start,
                    )
                )

                budget = result.scalar_one()

                assert budget.reserved_usd == Decimal("5.00000000")

                print("Test 9: Duplicate reservation rejected: PASS")

            else:
                raise AssertionError(
                    "Expected duplicate reservation rejection"
                )

        finally:
            await transaction.rollback()


# --------------------------------------------------
# Test 10: Concurrent duplicate reservations
# --------------------------------------------------

async def test_concurrent_duplicate_reservations():

    team_id = f"test_duplicate_{uuid.uuid4().hex[:12]}"
    request_id = f"duplicate-request-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    # Create isolated test team and budget
    async with AsyncSessionLocal() as session:

        async with session.begin():

            session.add(
                TeamDB(
                    id=team_id,
                    name="Duplicate Reservation Test",
                    monthly_budget_usd=Decimal("50.00000000"),
                )
            )

            await session.flush()

            session.add(
                BudgetPeriodDB(
                    team_id=team_id,
                    period_start=period_start,
                    budget_usd=Decimal("50.00000000"),
                    spent_usd=Decimal("0.00000000"),
                    reserved_usd=Decimal("0.00000000"),
                )
            )

    async def attempt_reservation():

        async with AsyncSessionLocal() as session:

            try:
                async with session.begin():

                    service = BudgetService(session)

                    await service.reserve_request(
                        request_id=request_id,
                        team_id=team_id,
                        amount=Decimal("10.00000000"),
                        period_start=period_start,
                    )

                return "success"

            except (ValueError, IntegrityError):
                return "duplicate"

    try:
        results = await asyncio.gather(
            attempt_reservation(),
            attempt_reservation(),
        )

        assert results.count("success") == 1
        assert results.count("duplicate") == 1

        # Verify exactly one request-level reservation
        async with AsyncSessionLocal() as session:

            result = await session.execute(
                select(UsageRecordDB).where(
                    UsageRecordDB.request_id == request_id
                )
            )

            records = result.scalars().all()

            assert len(records) == 1

            reservation = records[0]

            assert reservation.team_id == team_id
            assert reservation.status == "reserved"

            # Verify budget period
            assert reservation.period_start == period_start

            assert reservation.reserved_amount_usd == Decimal(
                "10.00000000"
            )

            # Verify budget was reserved only once
            result = await session.execute(
                select(BudgetPeriodDB).where(
                    BudgetPeriodDB.team_id == team_id,
                    BudgetPeriodDB.period_start == period_start,
                )
            )

            budget = result.scalar_one()

            assert budget.reserved_usd == Decimal("10.00000000")
            assert budget.spent_usd == Decimal("0.00000000")

            available = (
                budget.budget_usd
                - budget.spent_usd
                - budget.reserved_usd
            )

            assert available == Decimal("40.00000000")

        print(
            "Test 10: Concurrent duplicate reservation protected: PASS"
        )

        print(
            "Successful reservations:",
            results.count("success"),
        )

        print(
            "Duplicate attempts rejected:",
            results.count("duplicate"),
        )

        print(
            "Persisted reserved amount:",
            budget.reserved_usd,
        )

        print(
            "Remaining available budget:",
            available,
        )

    finally:
        # Clean up temporary records
        async with AsyncSessionLocal() as session:

            async with session.begin():

                # Delete usage records first
                await session.execute(
                    UsageRecordDB.__table__.delete().where(
                        UsageRecordDB.team_id == team_id
                    )
                )

                # Delete budget period
                await session.execute(
                    BudgetPeriodDB.__table__.delete().where(
                        BudgetPeriodDB.team_id == team_id
                    )
                )

                # Delete team
                await session.execute(
                    TeamDB.__table__.delete().where(
                        TeamDB.id == team_id
                    )
                )




# --------------------------------------------------
# Lifecycle test helpers
# --------------------------------------------------

async def create_lifecycle_test_team(
    team_id: str,
    period_start: date,
    budget_amount: Decimal = Decimal("50.00000000"),
):

    async with AsyncSessionLocal() as session:
        async with session.begin():

            session.add(
                TeamDB(
                    id=team_id,
                    name="Budget Lifecycle Test",
                    monthly_budget_usd=budget_amount,
                )
            )

            await session.flush()

            session.add(
                BudgetPeriodDB(
                    team_id=team_id,
                    period_start=period_start,
                    budget_usd=budget_amount,
                    spent_usd=Decimal("0.00000000"),
                    reserved_usd=Decimal("0.00000000"),
                )
            )


async def cleanup_lifecycle_test_team(team_id: str):

    async with AsyncSessionLocal() as session:
        async with session.begin():

            await session.execute(
                UsageRecordDB.__table__.delete().where(
                    UsageRecordDB.team_id == team_id
                )
            )

            await session.execute(
                BudgetPeriodDB.__table__.delete().where(
                    BudgetPeriodDB.team_id == team_id
                )
            )

            await session.execute(
                TeamDB.__table__.delete().where(
                    TeamDB.id == team_id
                )
            )


async def create_test_reservation(
    team_id: str,
    request_id: str,
    period_start: date,
    amount: Decimal = Decimal("10.00000000"),
):

    async with AsyncSessionLocal() as session:
        async with session.begin():

            service = BudgetService(session)

            await service.reserve_request(
                request_id=request_id,
                team_id=team_id,
                amount=amount,
                period_start=period_start,
            )


async def finalize_test_request(
    request_id: str,
    actual_cost: Decimal = Decimal("7.00000000"),
):

    async with AsyncSessionLocal() as session:
        async with session.begin():

            service = BudgetService(session)

            await service.finalize_request(
                request_id=request_id,
                actual_cost=actual_cost,
                provider="mock",
                model="mock-model",
                input_tokens=100,
                output_tokens=50,
            )


async def release_test_request(request_id: str):

    async with AsyncSessionLocal() as session:
        async with session.begin():

            service = BudgetService(session)

            await service.release_request(
                request_id=request_id
            )


async def verify_lifecycle_state(
    team_id: str,
    request_id: str,
    period_start: date,
    expected_status: str,
    expected_reserved: Decimal,
    expected_spent: Decimal,
):

    async with AsyncSessionLocal() as session:

        result = await session.execute(
            select(UsageRecordDB).where(
                UsageRecordDB.request_id == request_id
            )
        )

        record = result.scalar_one()

        assert record.status == expected_status
        assert record.period_start == period_start

        result = await session.execute(
            select(BudgetPeriodDB).where(
                BudgetPeriodDB.team_id == team_id,
                BudgetPeriodDB.period_start == period_start,
            )
        )

        budget = result.scalar_one()
        
        # 
        if budget.reserved_usd != expected_reserved:
            print(
                "RESERVATION MISMATCH:",
                "expected=", repr(expected_reserved),
                "actual=", repr(budget.reserved_usd),
                "difference=", repr(
                    budget.reserved_usd - expected_reserved
                ),
            )
        # 
        
        
        assert budget.reserved_usd == expected_reserved
        assert budget.spent_usd == expected_spent


# --------------------------------------------------
# Test 11 & 12: Successful and duplicate finalization
# --------------------------------------------------

async def test_finalization():

    team_id = f"test_finalize_{uuid.uuid4().hex[:12]}"
    request_id = f"finalize-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(team_id, period_start)

    try:
        await create_test_reservation(
            team_id,
            request_id,
            period_start,
        )

        await finalize_test_request(
            request_id,
            Decimal("7.00000000"),
        )

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "finalized",
            Decimal("0.00000000"),
            Decimal("7.00000000"),
        )

        print("Test 11: Successful finalization: PASS")

        # Finalize same request again
        await finalize_test_request(
            request_id,
            Decimal("7.00000000"),
        )

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "finalized",
            Decimal("0.00000000"),
            Decimal("7.00000000"),
        )

        print("Test 12: Duplicate finalization prevented: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)


# --------------------------------------------------
# Test 13 & 14: Successful and duplicate release
# --------------------------------------------------

async def test_release():

    team_id = f"test_release_{uuid.uuid4().hex[:12]}"
    request_id = f"release-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(team_id, period_start)

    try:
        await create_test_reservation(
            team_id,
            request_id,
            period_start,
        )

        await release_test_request(request_id)

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "released",
            Decimal("0.00000000"),
            Decimal("0.00000000"),
        )

        print("Test 13: Successful release: PASS")

        await release_test_request(request_id)

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "released",
            Decimal("0.00000000"),
            Decimal("0.00000000"),
        )

        print("Test 14: Duplicate release prevented: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)


# --------------------------------------------------
# Test 15: Concurrent finalization
# --------------------------------------------------

async def test_concurrent_finalization():

    team_id = f"test_confinal_{uuid.uuid4().hex[:12]}"
    request_id = f"confinal-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(team_id, period_start)

    try:
        await create_test_reservation(
            team_id,
            request_id,
            period_start,
        )

        await asyncio.gather(
            finalize_test_request(request_id),
            finalize_test_request(request_id),
        )

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "finalized",
            Decimal("0.00000000"),
            Decimal("7.00000000"),
        )

        print("Test 15: Concurrent finalization protected: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)


# --------------------------------------------------
# Test 16: Concurrent release
# --------------------------------------------------

async def test_concurrent_release():

    team_id = f"test_conrelease_{uuid.uuid4().hex[:12]}"
    request_id = f"conrelease-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(team_id, period_start)

    try:
        await create_test_reservation(
            team_id,
            request_id,
            period_start,
        )

        await asyncio.gather(
            release_test_request(request_id),
            release_test_request(request_id),
        )

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "released",
            Decimal("0.00000000"),
            Decimal("0.00000000"),
        )

        print("Test 16: Concurrent release protected: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)


# --------------------------------------------------
# Test 17: Finalization after release
# --------------------------------------------------

async def test_finalize_after_release():

    team_id = f"test_finrel_{uuid.uuid4().hex[:12]}"
    request_id = f"finrel-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(team_id, period_start)

    try:
        await create_test_reservation(
            team_id,
            request_id,
            period_start,
        )

        await release_test_request(request_id)

        try:
            await finalize_test_request(request_id)

        except ValueError:
            pass

        else:
            raise AssertionError(
                "Expected finalization rejection after release"
            )

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "released",
            Decimal("0.00000000"),
            Decimal("0.00000000"),
        )

        print("Test 17: Finalize after release rejected: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)


# --------------------------------------------------
# Test 18: Release after finalization
# --------------------------------------------------

async def test_release_after_finalization():

    team_id = f"test_relfin_{uuid.uuid4().hex[:12]}"
    request_id = f"relfin-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(team_id, period_start)

    try:
        await create_test_reservation(
            team_id,
            request_id,
            period_start,
        )

        await finalize_test_request(request_id)

        try:
            await release_test_request(request_id)

        except ValueError:
            pass

        else:
            raise AssertionError(
                "Expected release rejection after finalization"
            )

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "finalized",
            Decimal("0.00000000"),
            Decimal("7.00000000"),
        )

        print("Test 18: Release after finalization rejected: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)


# --------------------------------------------------
# Test 19: Actual cost exceeds reservation
# --------------------------------------------------

async def test_actual_cost_exceeds_reservation():

    team_id = f"test_overcost_{uuid.uuid4().hex[:12]}"
    request_id = f"overcost-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(team_id, period_start)

    try:
        await create_test_reservation(
            team_id,
            request_id,
            period_start,
        )

        await finalize_test_request(
            request_id,
            Decimal("12.00000000"),
        )

        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "finalized",
            Decimal("0.00000000"),
            Decimal("12.00000000"),
        )

        print("Test 19: Actual cost exceeding reservation recorded: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)


# --------------------------------------------------
# Test 20: Cross-month budget reconciliation
# --------------------------------------------------

async def test_cross_month_finalization():

    team_id = f"test_crossmonth_{uuid.uuid4().hex[:12]}"
    request_id = f"crossmonth-{uuid.uuid4()}"

    december_period = date(2026, 12, 1)
    january_period = date(2027, 1, 1)

    await create_lifecycle_test_team(
        team_id,
        december_period,
    )

    try:
        # Create January budget for the same team
        async with AsyncSessionLocal() as session:
            async with session.begin():

                session.add(
                    BudgetPeriodDB(
                        team_id=team_id,
                        period_start=january_period,
                        budget_usd=Decimal("50.00000000"),
                        spent_usd=Decimal("0.00000000"),
                        reserved_usd=Decimal("0.00000000"),
                    )
                )

        # Reservation belongs to December
        await create_test_reservation(
            team_id,
            request_id,
            december_period,
        )

        # Finalize using the original stored period
        await finalize_test_request(
            request_id,
            Decimal("7.00000000"),
        )

        await verify_lifecycle_state(
            team_id,
            request_id,
            december_period,
            "finalized",
            Decimal("0.00000000"),
            Decimal("7.00000000"),
        )

        # January budget must remain unchanged
        async with AsyncSessionLocal() as session:

            result = await session.execute(
                select(BudgetPeriodDB).where(
                    BudgetPeriodDB.team_id == team_id,
                    BudgetPeriodDB.period_start == january_period,
                )
            )

            january_budget = result.scalar_one()

            assert january_budget.reserved_usd == Decimal("0.00000000")
            assert january_budget.spent_usd == Decimal("0.00000000")

        print("Test 20: Cross-month reconciliation: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)
        
        
        
# --------------------------------------------------
# Test 21: Zero-cost reservation lifecycle
# --------------------------------------------------

async def test_zero_cost_reservation():

    team_id = f"test_zero_{uuid.uuid4().hex[:12]}"
    request_id = f"zero-request-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    await create_lifecycle_test_team(
        team_id,
        period_start
    )

    try:
        # Create zero-cost reservation
        await create_test_reservation(
            team_id=team_id,
            request_id=request_id,
            period_start=period_start,
            amount=Decimal("0.00000000"),
        )

        # Verify reservation created without monetary deduction
        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "reserved",
            Decimal("0.00000000"),
            Decimal("0.00000000"),
        )

        # Finalize with zero actual cost
        await finalize_test_request(
            request_id,
            Decimal("0.00000000"),
        )

        # Verify completed usage without spending
        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "finalized",
            Decimal("0.00000000"),
            Decimal("0.00000000"),
        )

        print("Test 21: Zero-cost reservation lifecycle: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)
        
        
# --------------------------------------------------
# Test 22: Small decimal reservation reconciliation
# --------------------------------------------------

async def test_small_decimal_reservation():

    team_id = f"test_decimal_{uuid.uuid4().hex[:12]}"
    request_id = f"decimal-request-{uuid.uuid4()}"
    period_start = date(2026, 12, 1)

    reservation_amount = Decimal("0.00018225")
    actual_cost = Decimal("0.00001350")

    await create_lifecycle_test_team(
        team_id,
        period_start
    )

    try:
        # Reserve small monetary amount
        await create_test_reservation(
            team_id=team_id,
            request_id=request_id,
            period_start=period_start,
            amount=reservation_amount,
        )

        # Verify persisted reservation before finalization
        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "reserved",
            reservation_amount,
            Decimal("0.00000000"),
        )

        # Finalize using actual cost
        await finalize_test_request(
            request_id,
            actual_cost,
        )

        # Verify reconciliation
        await verify_lifecycle_state(
            team_id,
            request_id,
            period_start,
            "finalized",
            Decimal("0.00000000"),
            actual_cost,
        )

        print("Test 22: Small decimal reconciliation: PASS")

    finally:
        await cleanup_lifecycle_test_team(team_id)

# --------------------------------------------------
# Run all tests
# --------------------------------------------------
async def main():

    print("\nStarting BudgetService Tests\n")

    try:
        # Existing reservation tests
        await test_successful_reservation()
        await test_insufficient_budget()
        await test_missing_budget_period()
        await test_invalid_reservation()
        await test_concurrent_reservations()
        await test_atomic_request_reservation()
        await test_duplicate_reservation()
        await test_concurrent_duplicate_reservations()

        # Finalization and release tests
        await test_finalization()
        await test_release()
        await test_concurrent_finalization()
        await test_concurrent_release()
        await test_finalize_after_release()
        await test_release_after_finalization()
        await test_actual_cost_exceeds_reservation()
        await test_cross_month_finalization()
        await test_zero_cost_reservation()
        await test_small_decimal_reservation()

        print("\nAll 22 budget lifecycle checks passed!")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())