# 0020. Each plan stores its engine inputs, so it can be replayed

- Status: Accepted
- Date: 2026-12-10

## Context
The design doc ("Keeping the engine trustworthy") asks for replay: re-run each stored plan's
recorded inputs through the engine, and require the output to match the stored plan exactly.
Bank connections and auto-detection are next. They will change what feeds the engine, so replay
is how we will know the engine itself did not change.

**Plans do not store their inputs today.** A `paycheck_plans` row keeps:
- `engine_version`;
- `input_hash`, the SHA-256 of `canonical_input` (ADR 0011);
- two inputs: `paycheck_amount_cents` and `available_balance_cents`;
- the output: every allocation with its `Basis`, the goal projections, Safe to Spend and the
  reserve deficit.

A hash can confirm that some inputs are the same. It cannot give the inputs back.

**The database cannot stand in for the inputs either.** Committing a plan raises reserves and
goal progress (ADR 0011). Payments draw reserves down and lower debt balances. Users edit and
delete bills. Each of these changes the state the plan was made from, and nothing records the
earlier state. So no stored plan can be replayed today.

**`canonical_input` cannot simply be stored.** It is a hash format, and two of its choices do
not suit replay:
- **It sorts every collection by id, but plan output depends on input order.** Goal projections
  come out in the order of `FinancialState.goals`. The loader orders goals by priority, then name,
  then id. Stored projections record their `position`. Reversing the goals in a golden scenario
  leaves every dollar the same, but reverses the projections (checked while writing Milestone
  4A's golden scenarios). Replaying an id-sorted document would report differences that are not
  real.
- **It is pinned by a golden hash test.** Changing it makes every draft out of date.

## Decision

### 1. Every plan stores the exact inputs it was planned from
- New column `paycheck_plans.engine_input` (JSONB). It holds one document: `as_of`, the
  paycheck, and the whole `FinancialState`, **with every collection in the order the engine
  received it**. Money is integer cents (ADR 0001), dates are ISO strings, and enums are their
  values. A `"format": 1` key lets the document change later without guessing.
- **What it leaves out:** only payments due on or before the pay date. `plan_paycheck` never
  reads them: it starts from the first due date after the payday, and `canonical_input` already
  relies on this. Leaving them out keeps the document from growing with every payment a user
  has ever made. A new Hypothesis property in the engine pins the rule: adding payments due on
  or before the pay date never changes a plan. Everything else is kept, including $0 reserves.
- It is written in `new_plan_rows`, for every plan, draft or not. Committing does not plan
  again: it checks the hash and promotes the draft. So a committed plan's snapshot is exactly
  what commit verified.
- `input_hash` and `canonical_input` stay as they are. No draft goes out of date. A test pins
  the link between them: decoding a stored snapshot and hashing it gives the plan's
  `input_hash`.

### 2. The codec lives in the backend
`app/services/plan_inputs.py` gets `snapshot(state, paycheck, as_of) -> dict` and
`from_snapshot(dict) -> (state, paycheck, as_of)`, next to `canonical_input`. The snapshot is a
storage format (ADR 0008), and the engine has no storage formats. Both functions are pure; a
Hypothesis round-trip test covers them. The golden scenarios keep their own format, decimal
strings written for people to read, which never needs to match what is stored.

### 3. Replay compares the engine's output with the stored plan
`replay(plan) -> ReplayResult` decodes the snapshot, runs `plan_paycheck`, and compares the
result with the stored rows field by field:
- `next_pay_date`, Safe to Spend, the reserve deficit, and the paycheck amount and balance used;
- every allocation, in position: tier, target, requested, funded and all `Basis` columns;
- every goal projection, in position.

It reports each difference by name (`allocations[2] (debt_minimum car).funded: 75.00 -> 25.00`),
as the golden test does. Explanations are not stored (ADR 0011: they are written when a plan is
read), so replay does not cover them. The golden scenarios do.

- **Plans from the current `ENGINE_VERSION` must match exactly.** A mismatch is a failure.
- **Plans from an older version are counted, not failed.** A version bump says that planning
  changed, so some old plans are expected to come out differently. Their count shows what a
  bump changes: "0.3.0 → 0.4.0: 12 of 40 stored plans would change." Run it before each bump.
- **Plans stored before this migration have no snapshot.** Replay skips them and says how many.

### 4. Where replay runs
- **A command against any database:**
  `uv run python backend/scripts/replay_plans.py`. It exits non-zero on any current-version
  mismatch. Run it against the dev database before every engine change is committed, and
  later against production.
- **In CI:** CI's database starts empty, so there are no real plans to replay. Two parts:
  1. A database test generates plans through `PlanService` for several setups (two jobs,
     payments, reserves, deadlines passed) and replays every stored plan. This tests the
     write path and the codec end to end.
  2. **Real plans never go into the repository**, not even with names replaced: real
     amounts and dates are private. When real use shows a new pattern, it becomes a made-up
     golden scenario of the same shape (engine/tests/golden/README.md).

### 5. Migration (written and run only after this ADR is accepted)
- Revision `40376f880601`: `ALTER TABLE paycheck_plans ADD COLUMN engine_input JSONB NULL`.
- **No backfill.** The state an old plan was made from is gone, so any backfill would be
  invented. Existing rows stay NULL, meaning "made before snapshots".
- Every new plan carries a snapshot. Instead of a CHECK, a database test asserts that a
  generated plan has one. A CHECK would need a cutoff date to let the old rows through.
- Downgrade drops the column.
- Back up first (`uv run python infra/db.py backup`), as the README says.

## Consequences
- Every plan can be re-run and checked from now on. The golden scenarios cover cases we wrote
  by hand, and replay covers the plans that actually happened.
- **Storage:** typically a few kilobytes per plan, compressed by Postgres (TOAST). Each
  regeneration stores a new version, so a busy payday might store five. That is acceptable at
  this scale; old superseded drafts could be pruned later.
- **Privacy:** a snapshot copies names and amounts that are already in the user's rows, and
  plans already copy names (ADR 0011). Deleting the account deletes plans, by cascade, so the
  snapshots go with them. A deleted bill's name stays in the snapshots of old plans, as it
  already stays in their allocations.
- Plans made before the migration can never be replayed.
- The order dependency stays. Goal projections still follow the input order, and the snapshot
  keeps that order. Having the engine sort projections itself would remove the dependency, but
  it changes output, so it needs a version bump of its own. Not part of this ADR.
- Not chosen:
  - Replaying from the current database: it changes on every commit.
  - Storing `canonical_input`: it is sorted and lossy, and pinned to the hash.
  - Event-sourcing the user's state: far more than replay needs.
  - A separate 1:1 table: JSONB is stored out of line when it is large anyway, so it saves
    nothing.
