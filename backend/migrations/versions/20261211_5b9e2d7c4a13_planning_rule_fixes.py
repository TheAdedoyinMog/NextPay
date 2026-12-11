"""planning rule fixes

Revision ID: 5b9e2d7c4a13
Revises: 40376f880601
Create Date: 2026-12-11 18:00:00.000000+00:00

Milestone 4B, engine 0.4.0 (ADRs 0022 and 0023).

- ``goals``: every emergency goal has a target date (``deadline``). Existing ones
  without a date get the day 6 months after this migration runs, in their owner's
  time zone (ADR 0022 §4). A month-end date moves back to the shorter month's last
  day, as the engine's ``emergency_fund_default_target`` does. A CHECK keeps it so.
- ``allocations.reason`` allows ``emergency_fund_date_passed``. The CHECK lists the
  engine's ``Reason`` values in the enum's order, as the models build it.
- ``goal_projections.rate_cents``: what each later paycheck is assumed to put toward
  the goal (ADR 0023). Existing rows get their ``contribution_cents``, which is
  exactly what plans made before 0.4.0 assumed, so they read word for word as before.

Downgrade drops the CHECK and the column. It maps ``emergency_fund_date_passed``
lines back to ``emergency_fund``, and keeps the backfilled dates: they are the
user's data now. Like every migration, this file is frozen: it never imports the app.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5b9e2d7c4a13"
down_revision: str | None = "40376f880601"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REASONS_BEFORE = (
    "bill_due",
    "essential",
    "essential_prorated",
    "debt_minimum",
    "debt_payoff",
    "emergency_fund",
    "goal_deadline",
    "goal_no_deadline",
    "goal_deadline_passed",
)
_REASONS_AFTER = (
    "bill_due",
    "essential",
    "essential_prorated",
    "debt_minimum",
    "debt_payoff",
    "emergency_fund",
    "emergency_fund_date_passed",
    "goal_deadline",
    "goal_no_deadline",
    "goal_deadline_passed",
)

_BACKFILL_EMERGENCY_TARGET_DATES = """
UPDATE goals AS g
SET deadline = ((now() AT TIME ZONE u.timezone)::date + interval '6 months')::date
FROM users AS u
WHERE u.id = g.user_id
  AND g.kind = 'emergency'
  AND g.deadline IS NULL
"""


def _reason_check(values: Sequence[str]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.create_check_constraint(
        op.f("ck_allocations_reason"), "allocations", f"reason IN ({allowed})"
    )


def upgrade() -> None:
    op.execute(_BACKFILL_EMERGENCY_TARGET_DATES)
    op.create_check_constraint(
        op.f("ck_goals_emergency_has_target_date"),
        "goals",
        "kind <> 'emergency' OR deadline IS NOT NULL",
    )

    op.drop_constraint(op.f("ck_allocations_reason"), "allocations", type_="check")
    _reason_check(_REASONS_AFTER)

    op.add_column("goal_projections", sa.Column("rate_cents", sa.BigInteger(), nullable=True))
    op.execute("UPDATE goal_projections SET rate_cents = contribution_cents")
    op.alter_column("goal_projections", "rate_cents", existing_type=sa.BigInteger(), nullable=False)
    op.create_check_constraint(
        op.f("ck_goal_projections_rate_not_negative"), "goal_projections", "rate_cents >= 0"
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_goal_projections_rate_not_negative"), "goal_projections", type_="check"
    )
    op.drop_column("goal_projections", "rate_cents")

    op.drop_constraint(op.f("ck_allocations_reason"), "allocations", type_="check")
    op.execute(
        "UPDATE allocations SET reason = 'emergency_fund' "
        "WHERE reason = 'emergency_fund_date_passed'"
    )
    _reason_check(_REASONS_BEFORE)

    op.drop_constraint(op.f("ck_goals_emergency_has_target_date"), "goals", type_="check")
