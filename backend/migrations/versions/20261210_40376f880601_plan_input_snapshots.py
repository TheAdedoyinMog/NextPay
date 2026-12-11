"""plan input snapshots

Revision ID: 40376f880601
Revises: e1a7c3f5b9d2
Create Date: 2026-12-10 18:00:00.000000+00:00

Milestone 4A (ADR 0020). ``paycheck_plans.engine_input`` holds the exact inputs a
plan was made from (as_of, the paycheck, and the whole FinancialState in the order
the engine received it), so the plan can be replayed through the engine and
checked against what was stored.

No backfill: the state an existing plan was made from is gone, and a guess would
be invented data. Existing plans keep NULL, meaning "made before snapshots"; replay
skips and counts them. Every new plan carries a snapshot (a database test checks it,
since a CHECK would need a cutoff for the old rows).

Downgrading drops the column and every snapshot in it. Like every migration, this
file is frozen: it never imports the app.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "40376f880601"
down_revision: str | None = "e1a7c3f5b9d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "paycheck_plans",
        sa.Column("engine_input", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("paycheck_plans", "engine_input")
