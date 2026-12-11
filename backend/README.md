# Backend

FastAPI app: `api` → `services` → `repositories`; services call the engine. Setup, the API and
the database commands are in the [main README](../README.md).

## Running the database tests locally

About a third of the backend tests need PostgreSQL. **Without it they skip, and pytest still
reports success**, so check the summary line: `587 skipped` means the database tests did not run.
CI always runs them.

1. Start Docker Desktop, then the database container:

   ```bash
   docker compose -f infra/docker-compose.yml up -d --wait
   ```

2. Set `NEXTPAY_TEST_DATABASE_URL`. The tests read it from the environment only, **not from
   `.env`**.

   ```bash
   # bash
   export NEXTPAY_TEST_DATABASE_URL=postgresql+psycopg://nextpay:nextpay@localhost:5432/nextpay_test
   ```

   ```powershell
   # PowerShell
   $env:NEXTPAY_TEST_DATABASE_URL = "postgresql+psycopg://nextpay:nextpay@localhost:5432/nextpay_test"
   ```

3. Run the tests: `uv run pytest`. The summary should show no skips.

The tests **drop and recreate** the database this URL names, and a `<name>_scratch` database
next to it. Point it only at `nextpay_test`, never at `nextpay` or anything with real data. The
tests pass their own URL to Alembic, so they never migrate the database in
`NEXTPAY_DATABASE_URL`.

## Replaying stored plans

Every plan stores the exact engine inputs it was made from (ADR 0020). To check that the
current engine still gives every stored plan exactly:

```bash
uv run python backend/scripts/replay_plans.py
```

- **What it reads:** the database in `NEXTPAY_DATABASE_URL` (or `.env`), in a read-only
  transaction.
- **When it fails:** it exits 1 if a plan made by the current `ENGINE_VERSION` now plans
  differently, and names each field that changed.
- **What it only counts:** plans made by an older engine version (a version bump is expected to
  change some), and plans stored before snapshots existed.
- **When to run it:** before committing any engine change, alongside the golden scenarios
  (`engine/tests/golden/README.md`).

Real plans never go into the repository, not even with names replaced. A pattern found in real
use becomes a made-up golden scenario of the same shape.
