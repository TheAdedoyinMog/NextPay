# Golden scenarios

Realistic paychecks with the exact plan the engine must give for them: every allocation and
its basis, Safe to Spend, goal projections, and every explanation sentence. They exist so that
the redesign, bank connections and auto-detection cannot change the planning math by accident
(design doc: "Keeping the engine trustworthy").

`test_golden_scenarios.py` plans every file in `scenarios/` and fails on any difference. The
failure lists each changed field (`allocations[2] (debt_minimum car).funded: "75.00" -> "25.00"`)
and then a unified diff of the whole plan.

## A scenario file

```json
{
  "description": "What the situation is, and the numbers a reader should expect, in words.",
  "expected_from_engine": "0.3.0",
  "input": { "as_of": "...", "paycheck": { ... }, "state": { ... } },
  "expected": { ... }
}
```

- `input` mirrors the engine's types field for field. Money is a decimal string (`"1500.00"`),
  read with `Money.parse`, never a float. Dates are ISO strings. Lists you leave out are empty;
  `no_deadline_goal_share_bps` defaults to 2000, and the paycheck's `expected_amount` to its
  source's. Any other key, including a misspelt one, is an error.
- `expected` is written by the update command, never by hand.
- `expected_from_engine` is the engine version that last changed `expected`.

## Adding a scenario

1. Write the file with `"expected_from_engine": null` and `"expected": null`, and work out the
   plan by hand in the description.
2. Run `uv run pytest engine/tests/test_golden_scenarios.py --update-golden`.
3. Check the generated `expected` against your hand-worked numbers before committing. A golden
   file that pins a wrong answer is worse than none.

To change an existing scenario's inputs, add a new scenario instead.

## The version-bump rule

**An existing scenario's expected output may change only together with an `ENGINE_VERSION` bump
(and an ADR).** A single snapshot of the repo cannot tell whether a file changed, so git is the
baseline:

- The test compares each scenario with its copy at a base commit: the merge base of
  `$NEXTPAY_GOLDEN_BASE` and `HEAD`, or `HEAD` itself when the variable is unset (so uncommitted
  edits are checked locally). If a scenario that has an expected output at the base now has a
  different one, while `ENGINE_VERSION` is the same as the base's, the test fails. This catches
  hand edits as well as the update command.
- The update command applies the same rule and refuses to write. Without git it falls back on
  the file's stamp: it will not change an expected output that this engine version wrote.
- New scenarios are always allowed.
- CI sets `NEXTPAY_GOLDEN_BASE` to the pull request's base (or, on a push to `main`, the commit
  before it) and checks out full history. With the variable set, a baseline git cannot read
  fails the test; it never skips. Locally, without git, that one test skips.

So when a planning change is intended: bump `ENGINE_VERSION` in
`engine/src/nextpay_engine/__init__.py` and the version in `engine/pyproject.toml` (a test
requires them to match; then run `uv lock`), write the ADR, run the update command, and review the
rewritten `expected` sections in the diff. Only the scenarios whose output really changed are
rewritten and restamped.

## Retiring a scenario

Scenarios are never edited to make them pass. When an accepted rule change makes a scenario's
inputs invalid, the scenario is **retired**:
- its file stays in place, unedited;
- it is listed below with the reason;
- it is added to `RETIRED` in `test_golden_scenarios.py`, with the error the engine now gives;
- a new scenario takes over its coverage.

A retired scenario is still checked: the test asserts that the engine refuses its inputs with
that error, so it can never quietly start passing or failing for some other reason.

| Scenario | Retired in | Why | Coverage moved to |
|---|---|---|---|
| `02_two_jobs_different_schedules` | engine 0.4.0 | Its emergency fund has no target date. Since ADR 0022 an emergency fund is paced to its target date, and the engine refuses one without a date (the database already did). | `12_two_jobs_with_a_dated_emergency_fund`: the same two jobs, combined timeline, moved payday and prorated groceries, with a dated fund. |
