"""Replaying stored plans through the engine (ADR 0020).

Each plan stores the exact inputs it was made from (``engine_input``). Replay
decodes them, plans again, builds the rows the plan service would store, and
compares them with the stored rows, column by column. Every column that holds
engine output is compared, found from the table, so a column added later is
compared too.

- A plan made by the current ``ENGINE_VERSION`` must match exactly. Its snapshot
  must also hash to its ``input_hash``.
- A plan made by an older version may differ: the version bump said planning
  changed. Such plans are counted, to show what a bump changes.
- A plan made before snapshots existed has none, and is skipped and counted.

Explanations are not stored, so replay does not cover them; the golden scenarios do.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum, StrEnum
from typing import Any

from sqlalchemy import inspect

import nextpay_engine as engine
from app.repositories.plans import PlanArchive, StoredPlan
from app.services.plan_inputs import from_snapshot, input_hash
from app.services.plan_records import new_plan_rows
from app.services.planning_state import PlanningInputs


class ReplayStatus(StrEnum):
    MATCHES = "matches"
    # Made by this engine version, yet planned differently now: a failure.
    DIFFERS = "differs"
    OLDER_ENGINE_MATCHES = "older_engine_matches"
    # Expected after a version bump.
    OLDER_ENGINE_DIFFERS = "older_engine_differs"
    NO_SNAPSHOT = "no_snapshot"


@dataclass(frozen=True, slots=True)
class ReplayResult:
    plan_id: Any
    version: int
    engine_version: str
    status: ReplayStatus
    differences: tuple[str, ...] = ()


# Not engine output: identity, lifecycle, and the inputs and their hash.
_PLAN_COLUMNS_NOT_COMPARED = frozenset(
    {
        "id",
        "user_id",
        "paycheck_id",
        "version",
        "status",
        "committed_at",
        "created_at",
        "updated_at",
        "engine_version",
        "input_hash",
        "balance_as_of",
        "engine_input",
    }
)
_LINE_COLUMNS_NOT_COMPARED = frozenset({"id", "user_id", "plan_id", "created_at"})
# Set NULL when the bill, expense, debt or goal is deleted; the snapshot still has the id.
_TARGET_COLUMNS = frozenset({"bill_id", "essential_expense_id", "debt_id", "goal_id"})


def replay_all(archive: PlanArchive) -> list[ReplayResult]:
    return [replay(stored) for stored in archive.every_plan()]


def replay(stored: StoredPlan) -> ReplayResult:
    plan = stored.plan
    if plan.engine_input is None:
        return ReplayResult(plan.id, plan.version, plan.engine_version, ReplayStatus.NO_SNAPSHOT)
    current = plan.engine_version == engine.ENGINE_VERSION
    state, paycheck, as_of = from_snapshot(plan.engine_input)

    differences: list[str] = []
    stored_paycheck = (str(stored.paycheck.income_source_id), stored.paycheck.pay_date)
    if (paycheck.source_id, paycheck.pay_date) != stored_paycheck:
        differences.append("paycheck: the snapshot is for a different paycheck")
    # The hash includes the engine version, so only the current version can match it.
    if current and input_hash(state, paycheck, as_of) != plan.input_hash:
        differences.append("input_hash: the snapshot does not hash to the plan's input_hash")

    result = engine.plan_paycheck(state, paycheck, as_of)
    replayed, allocations, projections = new_plan_rows(
        result,
        user_id=plan.user_id,
        paycheck_id=plan.paycheck_id,
        version=plan.version,
        input_hash=plan.input_hash,
        inputs=PlanningInputs(state, None),
    )
    differences += _compare_row(
        "plan", plan, replayed, _PLAN_COLUMNS_NOT_COMPARED, deleted_targets=False
    )
    differences += _compare_lines("allocations", stored.allocations, allocations)
    differences += _compare_lines("goal_projections", stored.projections, projections)

    if current:
        status = ReplayStatus.DIFFERS if differences else ReplayStatus.MATCHES
    elif differences:
        status = ReplayStatus.OLDER_ENGINE_DIFFERS
    else:
        status = ReplayStatus.OLDER_ENGINE_MATCHES
    return ReplayResult(plan.id, plan.version, plan.engine_version, status, tuple(differences))


def report(results: Sequence[ReplayResult]) -> tuple[str, bool]:
    """A summary for people, and whether any plan failed."""
    count = {status: 0 for status in ReplayStatus}
    for result in results:
        count[result.status] += 1
    lines = [
        f"Replayed {len(results)} stored plans with engine {engine.ENGINE_VERSION}.",
        f"  matches:     {count[ReplayStatus.MATCHES]}",
        f"  differs:     {count[ReplayStatus.DIFFERS]}",
        f"  no snapshot: {count[ReplayStatus.NO_SNAPSHOT]} (made before ADR 0020; skipped)",
    ]
    older: dict[str, list[ReplayResult]] = {}
    for result in results:
        if result.status in (ReplayStatus.OLDER_ENGINE_MATCHES, ReplayStatus.OLDER_ENGINE_DIFFERS):
            older.setdefault(result.engine_version, []).append(result)
    for version, made in sorted(older.items()):
        changed = sum(r.status is ReplayStatus.OLDER_ENGINE_DIFFERS for r in made)
        lines.append(
            f"  made by {version}: {changed} of {len(made)} would plan differently now (expected)"
        )
    failures = [r for r in results if r.status is ReplayStatus.DIFFERS]
    for failure in failures:
        lines.append(f"\nPlan {failure.plan_id} (version {failure.version}) differs:")
        lines += [f"  {difference}" for difference in failure.differences]
    return "\n".join(lines), bool(failures)


def _compare_lines(name: str, stored: Sequence[Any], replayed: Sequence[Any]) -> list[str]:
    differences: list[str] = []
    for index in range(max(len(stored), len(replayed))):
        if index >= len(replayed):
            differences.append(f"{name}[{index}] {_label(stored[index])}: not planned any more")
        elif index >= len(stored):
            differences.append(f"{name}[{index}] {_label(replayed[index])}: newly planned")
        else:
            differences += _compare_row(
                f"{name}[{index}] {_label(stored[index])}",
                stored[index],
                replayed[index],
                _LINE_COLUMNS_NOT_COMPARED,
                deleted_targets=True,
            )
    return differences


def _compare_row(
    where: str, stored: Any, replayed: Any, excluded: Iterable[str], *, deleted_targets: bool
) -> list[str]:
    differences: list[str] = []
    skip = set(excluded)
    for attribute in inspect(type(stored)).column_attrs:
        key = attribute.key
        if key in skip:
            continue
        was, now = getattr(stored, key), getattr(replayed, key)
        if deleted_targets and key in _TARGET_COLUMNS and was is None:
            continue  # the target was deleted since; its id lives on in the snapshot
        if was != now:
            differences.append(f"{where}.{key}: {_show(was)} -> {_show(now)}")
    return differences


def _label(row: Any) -> str:
    tier = getattr(row, "tier", None)
    return f"({tier.value} {row.name})" if tier is not None else f"({row.name})"


def _show(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, Enum):
        return str(value.value)
    return str(value)
