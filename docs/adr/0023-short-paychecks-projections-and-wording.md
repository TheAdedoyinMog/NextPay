# 0023. A short paycheck: projections at expected pay, and honest wording

- Status: Accepted
- Date: 2026-12-10

Ships in `ENGINE_VERSION` 0.4.0, together with ADRs 0021 and 0022.

## Context
Golden scenario 03: the $1,500 paycheck came in at $700. Rent, groceries and the car loan were
still covered, and the camera got $25 of its $66.67. Two things then go wrong:

- **The projection treats one short paycheck as permanent.** It assumes $25 every paycheck,
  so the camera "will be reached by Oct 12, 2029", and the plan suggests moving its deadline
  two years. The next paycheck will be $1,500 again.
- **The plan calls a goal getting less a shortfall.** The summary says "this paycheck can't
  cover everything, and 1 item is short". The line opens "Camera needs $66.67 from this
  paycheck". The app shows a red "Short by $41.67" under it. The design doc says the opposite:
  "A missed goal contribution just pushes that goal's date later. A missed bill is a red
  alert."

These belong in one ADR because both are about what a short paycheck means, and both change
the same explanations.

## Decision

### 1. Projections assume each later paycheck is the expected amount
- A projection now has two rates:
  - `contribution`: what this paycheck actually put toward the goal (unchanged);
  - `rate` (new field): what each later paycheck is assumed to put toward it.
- **`rate` comes from planning this same paycheck at its expected amount.** The engine runs
  the waterfall a second time with `actual_amount = None` and takes the goal's contribution
  from that run. When no actual amount is recorded (most plans), both runs are the same, so
  `rate == contribution` and nothing changes.
- **The projected date:** this paycheck counts at `contribution`, every later payday on the
  shared timeline counts at `rate`, and the date is the payday that reaches the target. Status
  (on track, behind) and the suggested date follow from it, as today.
- **The actual amount affects only this paycheck's funding.** A request never depends on
  `rate`.
- **Kept from today:** later paydays from a different income source are still assumed to
  contribute the same `rate`. The engine does not plan each future paycheck. A true
  per-paycheck forecast is the multi-paycheck timeline in Phase 8; doing it here would be a
  simulation, not a rule fix.

### 2. "Short" means a bill, an essential, or a debt minimum
- **The rule:** `Allocation.is_shortfall` (new) is true when a bill, essential or debt-minimum
  line is underfunded. An underfunded emergency-fund or goal line is not a shortfall: the goal
  just gets less.
- **The engine:** `PlanResult.shortfalls` (new) lists those lines. `underfunded` is unchanged,
  and the backend keeps it as data.
- **The API:** plan lines gain `is_shortfall`. `shortfall_cents` stays as it is, the amount by
  which a line got less than it asked for, for any line.
- **The app:** it shows the red "Short by $X" only when `is_shortfall`. A goal line shows only
  its explanation.

### 3. Exact wording

**Summary** (`explain_plan`):

| Situation | Sentence |
|---|---|
| A bill, essential or debt minimum is short | "Safe to Spend is $0: this paycheck can't cover everything, and 2 items are short. Bills not fully covered: Car insurance." (counts shortfalls only; otherwise as today) |
| Only goals got less | "Safe to Spend is $0: everything left went to your goals, and Camera got less than its plan this time." With several: "…and 2 goals got less than their plan this time: Camera, Trip." |
| Nothing got less | Unchanged |

**A goal or emergency-fund line that got less** (`explain_allocation`):
- Some money: "Camera's plan calls for $66.67 because its $2,000 is needed by Nov 20, 2027,
  split across the 30 paychecks before then. This paycheck could put $25 toward it."
- No money: "… This paycheck couldn't put anything toward it."
- This replaces "Camera needs $66.67 from this paycheck … Only $25 could go toward it this time,
  so it will take longer."
- Lines for bills, essentials and debts keep today's "needs … you're $X short".

**A projection whose `rate` differs from its `contribution`** (`explain_projection`):
- Behind: "This paycheck put $25 toward Camera. At $66.67 a paycheck after this, it will be
  reached by Nov 26, 2027, which misses its deadline of Nov 20, 2027. Consider moving it to
  Nov 26, 2027."
- On track, no deadline, and deadline passed: the same opening sentence, then today's sentence
  with "At $66.67 a paycheck after this, it".
- Nothing this paycheck: "Nothing went toward Camera this paycheck. At $66.67 a paycheck after
  this, …"
- When `rate == contribution`, every projection sentence is unchanged.

### 4. Schema change (in the same 0.4.0 migration as ADR 0022)
- Add `goal_projections.rate_cents BIGINT NOT NULL`, with `CHECK (rate_cents >= 0)`.
- **Backfill `rate_cents = contribution_cents`.** That is exactly what old plans assumed, so
  every stored plan keeps its projection sentences word for word.
- Downgrade drops the column.

## Consequences
- After a short paycheck, a goal slips by about the money it missed, not by years. In scenario
  03 the camera's projection goes from Oct 12, 2029 to Nov 26, 2027: one paycheck late, which
  is exactly what $41.67 short costs it.
- Red means a bill, essential or debt minimum. A goal that got less is described as getting
  less.
- A plan with a recorded actual amount runs the waterfall twice. It's pure and costs
  microseconds.
- Replay (ADR 0020) compares `rate_cents` automatically, because it reads columns from the
  table.
