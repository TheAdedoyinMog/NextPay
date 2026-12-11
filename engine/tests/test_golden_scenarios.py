"""Golden scenarios: realistic paychecks whose exact plans are pinned in the repo.

Each file in ``golden/scenarios`` holds a plan's inputs and the exact output the
engine must give for them: every allocation and its basis, Safe to Spend, goal
projections, and every explanation sentence. Any difference fails, with a
readable diff. How to add a scenario, and the version-bump rule, are in
``golden/README.md`` (design doc: "Keeping the engine trustworthy").

Expected outputs are written only by ``--update-golden``. Neither that command nor
a hand edit may change an existing scenario's expected output unless
``ENGINE_VERSION`` differs from the base commit's; git is the baseline.
"""

import dataclasses
import difflib
import functools
import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Any

import pytest

from nextpay_engine import (
    ENGINE_VERSION,
    Bill,
    BillRecurrence,
    Biweekly,
    Debt,
    EssentialExpense,
    EveryNMonths,
    FinancialState,
    Goal,
    GoalKind,
    IncomeSource,
    Money,
    Monthly,
    OneTime,
    Paycheck,
    Payment,
    PaymentKind,
    PaySchedule,
    PlanResult,
    Reserve,
    ReserveKind,
    SemiMonthly,
    Weekly,
    explain_allocation,
    explain_plan,
    explain_projection,
    plan_paycheck,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = Path(__file__).parent / "golden" / "scenarios"
SCENARIO_GIT_DIR = "engine/tests/golden/scenarios"
ENGINE_INIT_GIT_PATH = "engine/src/nextpay_engine/__init__.py"
ALL_SCENARIOS = sorted(SCENARIO_DIR.glob("*.json"))
README = Path(__file__).parent / "golden" / "README.md"

# Scenarios the engine now refuses, kept unedited with the reason (golden/README.md).
# Each is still checked: its inputs must be refused, with this message.
RETIRED: dict[str, str] = {
    # ADR 0022: an emergency fund is paced to its target date, which is now required.
    # Coverage moved to 12_two_jobs_with_a_dated_emergency_fund.
    "02_two_jobs_different_schedules": "an emergency goal needs a target date",
}
SCENARIOS = [path for path in ALL_SCENARIOS if path.stem not in RETIRED]

# A scenario that is another one with its inputs in a different order: same plan.
SHUFFLED_FROM: dict[str, str] = {"15_shuffled_inputs": "10_hundred_dollars_three_ways"}
UPDATE_COMMAND = "uv run pytest engine/tests/test_golden_scenarios.py --update-golden"
# The commit to compare against. Unset: HEAD, so uncommitted changes are checked.
# CI sets it, and then a missing git or an unknown commit fails instead of skipping.
BASE_ENV = "NEXTPAY_GOLDEN_BASE"


# --- The tests ----------------------------------------------------------------


@pytest.mark.parametrize("path", SCENARIOS, ids=[path.stem for path in SCENARIOS])
def test_scenario_matches_the_engine(path: Path, request: pytest.FixtureRequest) -> None:
    scenario = load_scenario(path)
    actual = plan_document(run(scenario["input"]))
    expected = scenario["expected"]
    if request.config.getoption("--update-golden"):
        update(path, scenario, actual)
        return
    if expected is None:
        pytest.fail(
            f"{path.name} has no expected output yet. Review it, then run:\n  {UPDATE_COMMAND}"
        )
    if actual != expected:
        pytest.fail(mismatch_report(path, expected, actual), pytrace=False)


def test_expected_outputs_change_only_with_an_engine_version_bump() -> None:
    base = git_base()
    if base is None:
        pytest.skip(f"no git baseline to compare with (set {BASE_ENV} to require one)")
    violations = [
        message
        for path in SCENARIOS
        if (message := version_rule_violation(base, path, load_scenario(path)["expected"]))
    ]
    assert not violations, "\n\n".join(violations)


def test_there_are_scenarios() -> None:
    assert len(SCENARIOS) >= 10


@pytest.mark.parametrize("name", list(RETIRED), ids=list(RETIRED))
def test_a_retired_scenario_is_refused_for_its_reason(name: str) -> None:
    scenario = load_scenario(SCENARIO_DIR / f"{name}.json")
    with pytest.raises(ValueError, match=RETIRED[name]):
        run(scenario["input"])
    assert f"`{name}`" in README.read_text(encoding="utf-8"), "list it as retired in the README"


@pytest.mark.parametrize("name", list(SHUFFLED_FROM), ids=list(SHUFFLED_FROM))
def test_a_shuffled_scenario_plans_exactly_like_its_original(name: str) -> None:
    """Every list in its inputs is reordered; the expected output is identical (ADR 0021)."""
    shuffled = load_scenario(SCENARIO_DIR / f"{name}.json")
    original = load_scenario(SCENARIO_DIR / f"{SHUFFLED_FROM[name]}.json")
    assert shuffled["input"] != original["input"]
    assert shuffled["expected"] == original["expected"]


def test_a_misspelt_input_key_is_an_error_not_a_default() -> None:
    scenario = load_scenario(SCENARIOS[0])
    scenario["input"]["state"]["bils"] = scenario["input"]["state"].pop("bills", [])
    with pytest.raises(ValueError, match=r"input\.state: unknown keys \['bils'\]"):
        run(scenario["input"])


def test_money_is_never_a_float() -> None:
    with pytest.raises(TypeError, match="must be a decimal string"):
        money(1500.0, "available_balance")


# --- Inputs: JSON to engine objects -------------------------------------------


def load_scenario(path: Path) -> dict[str, Any]:
    document = json.loads(path.read_text(encoding="utf-8"))
    fields = Fields(document, path.name)
    scenario = {
        "description": fields.required("description"),
        "expected_from_engine": fields.required("expected_from_engine"),
        "input": fields.required("input"),
        "expected": fields.required("expected"),
    }
    fields.done()
    return scenario


def run(document: Any) -> PlanResult:
    """Decode a scenario's input and plan it."""
    fields = Fields(document, "input")
    as_of = day(fields.required("as_of"), "input.as_of")
    state = decode_state(fields.required("state"))
    paycheck = decode_paycheck(fields.required("paycheck"), state)
    fields.done()
    return plan_paycheck(state, paycheck, as_of)


def decode_state(document: Any) -> FinancialState:
    fields = Fields(document, "input.state")
    state = FinancialState(
        available_balance=money(fields.required("available_balance"), "available_balance"),
        income_sources=fields.items("income_sources", decode_income_source),
        bills=fields.items("bills", decode_bill),
        essentials=fields.items("essentials", decode_essential),
        debts=fields.items("debts", decode_debt),
        goals=fields.items("goals", decode_goal),
        reserves=fields.items("reserves", decode_reserve),
        no_deadline_goal_share_bps=fields.optional("no_deadline_goal_share_bps", 2000),
        payments=fields.items("payments", decode_payment),
    )
    fields.done()
    return state


def decode_paycheck(document: Any, state: FinancialState) -> Paycheck:
    fields = Fields(document, "input.paycheck")
    source = state.income_source(fields.required("source_id"))
    expected = fields.optional("expected_amount", None)
    actual = fields.optional("actual_amount", None)
    paycheck = Paycheck(
        source_id=source.id,
        pay_date=day(fields.required("pay_date"), "pay_date"),
        expected_amount=source.expected_amount if expected is None else money(expected, "expected"),
        actual_amount=None if actual is None else money(actual, "actual_amount"),
    )
    fields.done()
    return paycheck


def decode_income_source(fields: "Fields") -> IncomeSource:
    return IncomeSource(
        id=fields.required("id"),
        name=fields.required("name"),
        schedule=decode_schedule(fields.required("schedule"), fields.where),
        expected_amount=money(fields.required("expected_amount"), fields.where),
    )


def decode_schedule(document: Any, where: str) -> PaySchedule:
    fields = Fields(document, f"{where}.schedule")
    kind = fields.required("type")
    schedule: PaySchedule
    if kind in ("weekly", "biweekly"):
        anchor = day(fields.required("anchor"), fields.where)
        schedule = Weekly(anchor) if kind == "weekly" else Biweekly(anchor)
    elif kind == "semi_monthly":
        schedule = SemiMonthly(fields.required("first_day"), fields.required("second_day"))
    elif kind == "monthly":
        schedule = Monthly(fields.required("day"))
    else:
        raise ValueError(f"{fields.where}: unknown schedule type {kind!r}")
    fields.done()
    return schedule


def decode_bill(fields: "Fields") -> Bill:
    return Bill(
        id=fields.required("id"),
        name=fields.required("name"),
        amount=money(fields.required("amount"), fields.where),
        recurrence=decode_recurrence(fields.required("recurrence"), fields.where),
        priority=fields.required("priority"),
    )


def decode_recurrence(document: Any, where: str) -> BillRecurrence:
    fields = Fields(document, f"{where}.recurrence")
    kind = fields.required("type")
    recurrence: BillRecurrence
    if kind == "one_time":
        recurrence = OneTime(day(fields.required("due"), fields.where))
    elif kind == "every_n_months":
        recurrence = EveryNMonths(
            day(fields.required("first_due"), fields.where), fields.required("months")
        )
    else:
        raise ValueError(f"{fields.where}: unknown recurrence type {kind!r}")
    fields.done()
    return recurrence


def decode_essential(fields: "Fields") -> EssentialExpense:
    return EssentialExpense(
        id=fields.required("id"),
        name=fields.required("name"),
        amount_per_period=money(fields.required("amount_per_period"), fields.where),
    )


def decode_debt(fields: "Fields") -> Debt:
    return Debt(
        id=fields.required("id"),
        name=fields.required("name"),
        balance=money(fields.required("balance"), fields.where),
        apr_bps=fields.required("apr_bps"),
        minimum_payment=money(fields.required("minimum_payment"), fields.where),
        due_day=fields.required("due_day"),
    )


def decode_goal(fields: "Fields") -> Goal:
    deadline = fields.required("deadline")
    return Goal(
        id=fields.required("id"),
        name=fields.required("name"),
        kind=GoalKind(fields.required("kind")),
        target=money(fields.required("target"), fields.where),
        current=money(fields.required("current"), fields.where),
        priority=fields.required("priority"),
        deadline=None if deadline is None else day(deadline, fields.where),
    )


def decode_reserve(fields: "Fields") -> Reserve:
    return Reserve(
        kind=ReserveKind(fields.required("kind")),
        target_id=fields.required("target_id"),
        amount=money(fields.required("amount"), fields.where),
    )


def decode_payment(fields: "Fields") -> Payment:
    return Payment(
        kind=PaymentKind(fields.required("kind")),
        target_id=fields.required("target_id"),
        due=day(fields.required("due"), fields.where),
        paid_on=day(fields.required("paid_on"), fields.where),
        amount=money(fields.required("amount"), fields.where),
    )


class Fields:
    """One JSON object's keys, taken one by one; any key left over is an error.

    Strict on purpose: a misspelt key must fail, never fall back to a default.
    """

    def __init__(self, document: Any, where: str) -> None:
        if not isinstance(document, dict):
            raise ValueError(f"{where}: expected an object, got {document!r}")
        self.where = where
        self._left = dict(document)

    def required(self, key: str) -> Any:
        if key not in self._left:
            raise ValueError(f"{self.where}: missing key {key!r}")
        return self._left.pop(key)

    def optional(self, key: str, default: Any) -> Any:
        return self._left.pop(key, default)

    def items[T](self, key: str, decode: "Callable[[Fields], T]") -> tuple[T, ...]:
        decoded: list[T] = []
        for index, item in enumerate(self.optional(key, [])):
            fields = Fields(item, f"{self.where}.{key}[{index}]")
            decoded.append(decode(fields))
            fields.done()
        return tuple(decoded)

    def done(self) -> None:
        if self._left:
            raise ValueError(f"{self.where}: unknown keys {sorted(self._left)}")


def money(value: Any, where: str) -> Money:
    """A decimal string such as "1500.00", parsed exactly. Never a float (ADR 0001)."""
    if not isinstance(value, str):
        raise TypeError(f'{where}: money must be a decimal string like "12.34", got {value!r}')
    return Money.parse(value)


def day(value: Any, where: str) -> date:
    if not isinstance(value, str):
        raise TypeError(f"{where}: a date must be an ISO string, got {value!r}")
    return date.fromisoformat(value)


# --- Output: the plan as a JSON document --------------------------------------

# Listed first, in this order; any field the engine adds later follows them.
_LEADING_KEYS = ("safe_to_spend", "reserve_deficit", "next_pay_date", "summary")


def plan_document(result: PlanResult) -> dict[str, Any]:
    """Every fact of the plan, plus the engine's explanation of each part.

    Built generically from the engine's dataclasses, so a field the engine adds
    shows up here, and changes every scenario's expected output, by itself.
    """
    encoded: dict[str, Any] = encode(result)
    # The paycheck and as_of are inputs, already in the scenario.
    del encoded["paycheck"], encoded["as_of"]
    encoded["summary"] = explain_plan(result)
    for row, allocation in zip(encoded["allocations"], result.allocations, strict=True):
        row["explanation"] = explain_allocation(allocation, result)
    for row, projection in zip(encoded["goal_projections"], result.goal_projections, strict=True):
        row["suggested_deadline"] = encode(projection.suggested_deadline)
        row["explanation"] = explain_projection(projection, result)
    leading = {key: encoded.pop(key) for key in _LEADING_KEYS}
    return leading | encoded


def encode(value: Any) -> Any:
    if isinstance(value, Money):
        return dollars(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, date):
        return value.isoformat()
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, tuple):
        return [encode(item) for item in value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: encode(getattr(value, field.name)) for field in dataclasses.fields(value)
        }
    raise TypeError(f"no golden encoding for {type(value).__name__}")


def dollars(amount: Money) -> str:
    """ "1500.00", "-0.05": what Money.parse reads back."""
    sign = "-" if amount.is_negative() else ""
    whole, cents = divmod(abs(amount.cents), 100)
    return f"{sign}{whole}.{cents:02d}"


# --- A readable diff ------------------------------------------------------------


def mismatch_report(path: Path, expected: Any, actual: Any) -> str:
    changes = "\n".join(f"  {line}" for line in differences(expected, actual))
    unified = "\n".join(
        difflib.unified_diff(
            pretty(expected).splitlines(),
            pretty(actual).splitlines(),
            fromfile=f"{path.name} (expected)",
            tofile="engine output",
            lineterm="",
        )
    )
    return (
        f"Golden scenario {path.stem!r} no longer matches the engine.\n\n"
        f"What changed (expected -> engine):\n{changes}\n\n"
        f"{unified}\n\n"
        "If the planning change is intended: bump ENGINE_VERSION, write an ADR, then run\n"
        f"  {UPDATE_COMMAND}\n"
        "and review the rewritten expected output by hand. Otherwise the engine has a bug."
    )


def differences(expected: Any, actual: Any, where: str = "") -> list[str]:
    """One line per differing leaf, e.g. ``allocations[2] (debt_minimum car).funded: ...``."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        lines: list[str] = []
        for key in [*expected, *(key for key in actual if key not in expected)]:
            here = f"{where}.{key}" if where else key
            if key not in actual:
                lines.append(f"{here}: removed (was {compact(expected[key])})")
            elif key not in expected:
                lines.append(f"{here}: added {compact(actual[key])}")
            else:
                lines += differences(expected[key], actual[key], here)
        return lines
    if isinstance(expected, list) and isinstance(actual, list):
        lines = []
        for index in range(max(len(expected), len(actual))):
            here = f"{where}[{index}]"
            if index >= len(actual):
                lines.append(f"{here}{label(expected[index])}: removed")
            elif index >= len(expected):
                lines.append(f"{here}{label(actual[index])}: added")
            else:
                lines += differences(expected[index], actual[index], here + label(expected[index]))
        return lines
    if expected != actual:
        return [f"{where}: {compact(expected)} -> {compact(actual)}"]
    return []


def label(item: Any) -> str:
    """ " (bill rent)" for an allocation, " (camera)" for a goal projection."""
    if isinstance(item, dict):
        if "tier" in item:
            return f" ({item['tier']} {item.get('target_id')})"
        if "goal_id" in item:
            return f" ({item['goal_id']})"
    return ""


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def pretty(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


# --- The version-bump rule, against a git baseline ----------------------------


@dataclass(frozen=True, slots=True)
class GitBase:
    commit: str
    engine_version: str
    # Each scenario file at the base, by file name, parsed.
    scenarios: dict[str, dict[str, Any]]


@functools.cache
def git_base() -> GitBase | None:
    """The commit to compare with: the merge base of ``$NEXTPAY_GOLDEN_BASE`` (or HEAD)
    and HEAD. None if there is no git to ask, unless the variable is set."""
    named = os.environ.get(BASE_ENV)
    try:
        commit = git("merge-base", named or "HEAD", "HEAD").strip()
        init = git("show", f"{commit}:{ENGINE_INIT_GIT_PATH}")
        match = re.search(r'^ENGINE_VERSION = "([^"]+)"$', init, re.MULTILINE)
        if match is None:
            raise RuntimeError(f"no ENGINE_VERSION in {ENGINE_INIT_GIT_PATH} at {commit}")
        listed = git("ls-tree", "--name-only", commit, f"{SCENARIO_GIT_DIR}/").split()
        scenarios = {
            Path(name).name: json.loads(git("show", f"{commit}:{name}"))
            for name in listed
            if name.endswith(".json")
        }
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        if named:
            raise RuntimeError(f"{BASE_ENV}={named!r} but git could not read it") from error
        return None
    return GitBase(commit, match.group(1), scenarios)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True, encoding="utf-8"
    ).stdout


def version_rule_violation(base: GitBase, path: Path, expected: Any) -> str | None:
    """Why ``expected`` may not replace the base's expected output, or None if it may.

    A new scenario, or one the base has no expected output for, may take any.
    """
    at_base = base.scenarios.get(path.name)
    if at_base is None or at_base.get("expected") is None or at_base["expected"] == expected:
        return None
    if base.engine_version != ENGINE_VERSION:
        return None
    changes = "\n".join(f"  {line}" for line in differences(at_base["expected"], expected))
    return (
        f"The expected output of golden scenario {path.stem!r} differs from commit "
        f"{base.commit[:12]}, but ENGINE_VERSION is still {ENGINE_VERSION}:\n{changes}\n"
        "A change to planning output needs an ENGINE_VERSION bump and an ADR "
        "(engine/tests/golden/README.md). To change a scenario's inputs, add a new scenario."
    )


def update(path: Path, scenario: dict[str, Any], actual: dict[str, Any]) -> None:
    """Write ``actual`` as the expected output, if the version-bump rule allows it."""
    if actual == scenario["expected"]:
        return
    base = git_base()
    if base is not None:
        refusal = version_rule_violation(base, path, actual)
        at_base = base.scenarios.get(path.name)
        restored = at_base is not None and at_base.get("expected") == actual
        stamp = at_base["expected_from_engine"] if at_base and restored else ENGINE_VERSION
    else:
        # No git: the file's stamp says which engine wrote its expected output.
        refusal = (
            f"{path.name}: its expected output was written by this engine version "
            f"({ENGINE_VERSION}); bump ENGINE_VERSION first."
            if scenario["expected"] is not None
            and scenario["expected_from_engine"] == ENGINE_VERSION
            else None
        )
        stamp = ENGINE_VERSION
    if refusal:
        pytest.fail(f"Not updated. {refusal}", pytrace=False)
    document = {
        "description": scenario["description"],
        "expected_from_engine": stamp,
        "input": scenario["input"],
        "expected": actual,
    }
    path.write_text(pretty(document) + "\n", encoding="utf-8", newline="\n")
