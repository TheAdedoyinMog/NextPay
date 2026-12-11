# 0022. The emergency fund is paced to a target date

- Status: Accepted
- Date: 2026-12-10

Ships in `ENGINE_VERSION` 0.4.0, together with ADRs 0021 and 0023.

## Context
Tier 4 asks for everything the emergency fund still needs, all at once. Until the fund is full,
it takes every dollar left after bills, essentials and debt minimums. Safe to Spend is then
$0, and the summary says the paycheck "can't cover everything" (golden scenario 02: $211.55 of
a $750 gap, Safe to Spend $0). A user who is saving $1,000 over a few months sees $0 to spend
on every payday. That is wrong, and it teaches people to ignore the number.

The backend already stores an optional `deadline` on every goal, emergency goals included.
The app's onboarding creates the suggested emergency fund with no date.

## Decision

### 1. The engine paces the emergency fund like a goal with a deadline
- The emergency goal's `deadline` is its **target date**.
- Tier 4 keeps its place: after debt minimums, before every other goal.
- It asks for `(target − saved) / paychecks before the target date`, rounded up to the cent.
  This is exactly the rule for goals with a deadline, counted on the same shared timeline, and
  a paycheck on the target date does not count. Paying that much every paycheck fills it on
  time.
- Its projection gets a status against its date (on track, behind, or date passed), as other
  goals' projections do.

### 2. A date that has passed moves forward in fixed 6-month steps
The backend always stores a date (§3). The engine still has to do something sensible when that
date has passed, or is too soon to help (the same test as other goals' deadlines).

- **The effective date:** the original target date plus 6 months. If that has also passed, or
  is too soon, plus another 6 months, as many times as needed. Each step is computed from the
  original date (target + 6k months), moved back to the month's last day when that month is
  shorter, so a date on the 31st never drifts to the 28th. This is the same rule
  `EveryNMonths` uses.
- **Paced as usual:** the fund asks for `(target − saved)` over the paychecks before the
  effective date, rounded up.
- **The date stays fixed:** it is worked out only from stored data (the target date, the pay
  date and `as_of`), so it does not move with each payday, and the fund really fills by it.
  The engine stays pure.
- **The prompt:** the line's reason is the new `emergency_fund_date_passed`, so the app asks
  the user to pick a new date. Its projection reports the date as passed and suggests one, as
  other goals' projections do.
- **Why not the leftover share**, as other goals with a passed deadline get: that would drop
  the emergency fund behind ordinary goals, the opposite of its tier.
- **Why not all of it at once:** that is the greedy behavior this ADR removes.
- **Why not a window that moves forward with every payday:** it is always 6 months away, so
  each paycheck funds about 1/13 of what is left and the fund never fills.

**No date at all is refused.** The engine's `Goal` refuses an emergency goal without a
`deadline` when it is constructed, as every engine type validates itself. So does the database
(§6), and so does the API (§3). The planner therefore has no rule for a missing date, so there
is no moving window that would never fill the fund.

Why a construction check and not a separate static type (`EmergencyFund` beside `goals`)?
A separate type would change the input-hash and snapshot formats and every layer that builds
goals, for no difference in what the planner can be given.

Golden scenario 02 had an emergency fund with no date. It is **retired**, not edited:
- its file stays as it was;
- the golden README lists it with the reason;
- a test asserts that the engine refuses its inputs for exactly that reason.

`12_two_jobs_with_a_dated_emergency_fund` takes over its coverage: the combined timeline, the
moved payday and the prorated groceries.

### 3. The backend makes sure every emergency goal has a date
- **The default:** 6 months after the goal is created, in the user's time zone. The rule lives
  in the engine, `emergency_fund_default_target(day)`: 6 calendar months later, moved back to
  the month's last day when that month is shorter (Aug 31 → Feb 28). ADR 0018 set the
  precedent of keeping date rules in the engine. The constant `EMERGENCY_FUND_DEFAULT_MONTHS = 6`
  is the same one §2 uses.
- **`POST /goals`:** an emergency goal sent with `deadline: null` gets the default. The
  response shows the date. Onboarding needs no change.
- **`PUT /goals/{id}`:** an emergency goal sent with `deadline: null` is refused with 422
  `validation_error`, naming `deadline` ("An emergency fund needs a target date"). PUT replaces
  the whole resource (ADR 0010), and silently resetting a date to "6 months from today" on an
  edit would surprise the user. The same applies to a goal changed to `kind: emergency`.
- **The database:** a CHECK makes sure an emergency goal always has a date.

### 4. Existing emergency goals without a date: backfilled
**Each one gets the date 6 months after the day the migration runs, in its owner's time zone.**
- **Not 6 months after `created_at`.** A goal older than 6 months would have a date in the past and drop straight into the
  date-passed rule. Every existing user gets a fresh, fair 6 months instead.
- **Not left NULL.** The engine refuses an emergency goal without a date (§2).
- The app shows the new date on the goal, and the user can change it.
- **Effect on your dev database:** its emergency goal, if it has no date, gets 6 months after
  the day you run the migration.

### 5. The app
- **Generated types:** regenerated. `Reason` gains `emergency_fund_date_passed`.
- **The goal form, for an emergency fund:** the date field is labeled "Target date".
  - When creating, the empty choice reads "6 months from today". The app shows that label; the
    backend works out the date.
  - When editing, there is no empty choice.
- **Not part of this change:** no date math and no money math in the app.

### 6. Schema change (one migration for 0.4.0, shared with ADR 0023)
- Backfill `goals.deadline` for emergency goals where it is NULL:
  `(now() AT TIME ZONE users.timezone)::date + interval '6 months'`. PostgreSQL moves a
  month-end date back the same way the engine does.
- Add `CHECK (kind <> 'emergency' OR deadline IS NOT NULL)`.
- Allow `emergency_fund_date_passed` in `allocations.reason`'s CHECK.
- Downgrade: drop the CHECK, and map `emergency_fund_date_passed` back to `emergency_fund`.
  Backfilled dates stay, because they are now the user's data.

## Wording (exact; the start of each sentence, up to "because", is unchanged from today)
- **Date ahead** (as goals with a deadline): "We put $30 toward Emergency fund because $750 of
  its $1,000 is still needed by Apr 15, 2027, split across the 25 paychecks before then."
- **Date passed:** "We put $57.70 toward Emergency fund because $750 of its $1,000 is still needed;
  its date (Oct 1) has passed, so it is now aimed at Apr 1, 2027, split across the 13 paychecks
  before then. Pick a new date to replace it." Too soon: "…; its date (Oct 15) is too soon for
  this paycheck to help, so it is now aimed at …"
- **Plans stored before 0.4.0** (their lines have no paychecks count) keep today's sentence:
  "…to reach its $1,000 target ($250 saved so far)."

## Consequences
- Safe to Spend is honest while an emergency fund fills. Scenario 02's setup with a dated fund
  (scenario 12) has $181.55 to spend, where 02 had $0.
- An emergency fund now always has a date. That is one more field in the app's goal form, and
  the API refuses a PUT with no date.
- Every existing emergency goal gets a new date, which its owner did not choose. The app shows
  it, and the owner can change it.
