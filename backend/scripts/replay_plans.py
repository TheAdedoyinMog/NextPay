"""Replay every stored plan through the engine and check it matches (ADR 0020).

    uv run python backend/scripts/replay_plans.py

Reads the database named by the database settings (``NEXTPAY_DATABASE_URL``, or
``.env``), in a read-only transaction: it never changes anything. Prints a summary
and exits 1 if a plan made by the current engine version plans differently now.
Run it before committing any engine change.
"""

import sys

from sqlalchemy import text

from app.db.session import get_sessionmaker
from app.repositories.plans import PlanArchive
from app.services.replay import replay_all, report


def main() -> int:
    with get_sessionmaker()() as session:
        session.execute(text("SET TRANSACTION READ ONLY"))
        results = replay_all(PlanArchive(session))
        session.rollback()
    summary, failed = report(results)
    print(summary)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
