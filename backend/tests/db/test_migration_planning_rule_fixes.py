"""Migration 5b9e2d7c4a13 (Milestone 4B, ADRs 0022 and 0023), on data stored before it."""

import uuid
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.exc import IntegrityError

from nextpay_engine import emergency_fund_default_target

BEFORE = "40376f880601"
REVISION = "5b9e2d7c4a13"
KIRITIMATI = "Pacific/Kiritimati"  # UTC+14: usually a day ahead of UTC


def insert(engine: Engine, table: str, **values: object) -> uuid.UUID:
    row_id = uuid.uuid4()
    columns = ", ".join(["id", *values])
    params = ", ".join([":id", *(f":{name}" for name in values)])
    with engine.begin() as connection:
        connection.execute(
            text(f"INSERT INTO {table} ({columns}) VALUES ({params})"), {"id": row_id, **values}
        )
    return row_id


@pytest.fixture
def before(scratch_url: URL, alembic_config_for: Callable[[URL], Config]) -> tuple[Engine, Config]:
    """A scratch database at the revision before this one."""
    config = alembic_config_for(scratch_url)
    command.upgrade(config, BEFORE)
    return create_engine(scratch_url), config


def test_emergency_goals_get_a_date_six_months_out_in_their_owners_time_zone(
    before: tuple[Engine, Config],
) -> None:
    engine, config = before
    try:
        utc = insert(engine, "users", timezone="UTC")
        east = insert(engine, "users", timezone=KIRITIMATI)
        goal = dict(target_cents=100_000, current_cents=0, priority=1)
        undated = insert(engine, "goals", user_id=utc, name="Fund", kind="emergency", **goal)
        ahead = insert(engine, "goals", user_id=east, name="Fund", kind="emergency", **goal)
        dated = insert(
            engine, "goals", user_id=utc, name="Fund2", kind="savings", deadline=None, **goal
        )

        command.upgrade(config, REVISION)

        with engine.connect() as connection:
            deadline = dict(connection.execute(text("SELECT id, deadline FROM goals")).all())
        for goal_id, zone in ((undated, "UTC"), (ahead, KIRITIMATI)):
            today = datetime.now(ZoneInfo(zone)).date()
            assert deadline[goal_id] == emergency_fund_default_target(today)
        assert deadline[dated] is None  # only emergency goals get one
    finally:
        engine.dispose()


def test_an_emergency_goal_can_no_longer_lose_its_date(before: tuple[Engine, Config]) -> None:
    engine, config = before
    try:
        user = insert(engine, "users")
        command.upgrade(config, REVISION)
        with pytest.raises(IntegrityError, match="ck_goals_emergency_has_target_date"):
            insert(
                engine,
                "goals",
                user_id=user,
                name="Fund",
                kind="emergency",
                target_cents=100_000,
                current_cents=0,
                priority=1,
            )
    finally:
        engine.dispose()


def test_stored_projections_keep_their_rate_as_their_contribution(
    before: tuple[Engine, Config],
) -> None:
    """Plans made before 0.4.0 projected at this paycheck's contribution (ADR 0023)."""
    engine, config = before
    try:
        user = insert(engine, "users")
        source = insert(
            engine,
            "income_sources",
            user_id=user,
            name="Job",
            expected_amount_cents=150_000,
            pay_frequency="biweekly",
            anchor_date="2026-10-02",
        )
        paycheck = insert(
            engine,
            "paychecks",
            user_id=user,
            income_source_id=source,
            pay_date="2026-10-02",
            expected_amount_cents=150_000,
        )
        plan = insert(
            engine,
            "paycheck_plans",
            user_id=user,
            paycheck_id=paycheck,
            version=1,
            status="draft",
            engine_version="0.3.0",
            input_hash="0" * 64,
            as_of="2026-10-02",
            next_pay_date="2026-10-16",
            paycheck_amount_cents=150_000,
            available_balance_cents=0,
            safe_to_spend_cents=75_833,
            reserve_deficit_cents=0,
        )
        insert(
            engine,
            "goal_projections",
            user_id=user,
            plan_id=plan,
            position=0,
            name="Camera",
            contribution_cents=6_667,
            still_needed_cents=193_333,
            status="on_track",
        )

        command.upgrade(config, REVISION)

        with engine.connect() as connection:
            rate = connection.execute(text("SELECT rate_cents FROM goal_projections")).scalar_one()
        assert rate == 6_667
    finally:
        engine.dispose()
