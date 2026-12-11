"""The canonical form of a plan's inputs, and its hash (ADR 0011).

``plan_paycheck`` is deterministic, so a plan is fully decided by the engine
version and the three things it is given: the state, the paycheck, and
``as_of``. Hashing them answers one question cheaply: would planning again give
the same plan? A draft whose hash no longer matches is out of date and cannot
be committed.

The canonical form is a JSON document built from the engine's own objects (so
it describes exactly what was planned), with every collection sorted by id,
keys sorted, no whitespace, money as integer cents, and dates as ISO strings.
Changing what goes into it changes every hash, which makes every existing draft
out of date; a golden test pins the format.

The snapshot (ADR 0020) is a different document: the exact inputs a plan was made
from, stored with the plan so it can be replayed. Unlike the canonical form it
keeps every collection in the order the engine received it, because output order
follows input order (goal projections follow ``state.goals``). Like the canonical
form, it leaves out payments due on or before the pay date, which the planner
never reads (an engine property test pins that).
"""

import hashlib
import json
from datetime import date
from typing import Any

import nextpay_engine as engine


def input_hash(state: engine.FinancialState, paycheck: engine.Paycheck, as_of: date) -> str:
    """SHA-256 (hex) of ``canonical_input``."""
    document = json.dumps(
        canonical_input(state, paycheck, as_of), sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(document.encode("utf-8")).hexdigest()


def canonical_input(
    state: engine.FinancialState, paycheck: engine.Paycheck, as_of: date
) -> dict[str, Any]:
    """Every fact the planner reads, and nothing else (no row ids of balances or
    payments, no timestamps), in a form that does not depend on the order rows were
    loaded."""
    return {
        "engine_version": engine.ENGINE_VERSION,
        "as_of": as_of.isoformat(),
        "paycheck": {
            "source_id": paycheck.source_id,
            "pay_date": paycheck.pay_date.isoformat(),
            "expected_cents": paycheck.expected_amount.cents,
            "actual_cents": _cents(paycheck.actual_amount),
        },
        "state": {
            "available_balance_cents": state.available_balance.cents,
            "no_deadline_goal_share_bps": state.no_deadline_goal_share_bps,
            "income_sources": _by_id(
                {
                    "id": source.id,
                    "name": source.name,
                    "expected_cents": source.expected_amount.cents,
                    "schedule": _schedule(source.schedule),
                }
                for source in state.income_sources
            ),
            "bills": _by_id(
                {
                    "id": bill.id,
                    "name": bill.name,
                    "amount_cents": bill.amount.cents,
                    "priority": bill.priority,
                    "recurrence": _recurrence(bill.recurrence),
                }
                for bill in state.bills
            ),
            "essentials": _by_id(
                {
                    "id": item.id,
                    "name": item.name,
                    "amount_per_period_cents": item.amount_per_period.cents,
                }
                for item in state.essentials
            ),
            "debts": _by_id(
                {
                    "id": debt.id,
                    "name": debt.name,
                    "balance_cents": debt.balance.cents,
                    "apr_bps": debt.apr_bps,
                    "minimum_payment_cents": debt.minimum_payment.cents,
                    "due_day": debt.due_day,
                }
                for debt in state.debts
            ),
            "goals": _by_id(
                {
                    "id": goal.id,
                    "name": goal.name,
                    "kind": goal.kind.value,
                    "target_cents": goal.target.cents,
                    "current_cents": goal.current.cents,
                    "priority": goal.priority,
                    "deadline": None if goal.deadline is None else goal.deadline.isoformat(),
                }
                for goal in state.goals
            ),
            # A $0 reserve is no reserve to the planner, so it must not change the hash.
            "reserves": sorted(
                (
                    {
                        "kind": reserve.kind.value,
                        "target_id": reserve.target_id,
                        "amount_cents": reserve.amount.cents,
                    }
                    for reserve in state.reserves
                    if not reserve.amount.is_zero()
                ),
                key=lambda reserve: (reserve["kind"], reserve["target_id"]),
            ),
            # Only payments for occurrences after this payday: the planner never reads the
            # others (ADR 0018). No ids, so two equal payments stay two entries.
            "payments": sorted(
                (
                    {
                        "kind": payment.kind.value,
                        "target_id": payment.target_id,
                        "due": payment.due.isoformat(),
                        "paid_on": payment.paid_on.isoformat(),
                        "amount_cents": payment.amount.cents,
                    }
                    for payment in state.payments
                    if payment.due > paycheck.pay_date
                ),
                key=lambda payment: (
                    payment["kind"],
                    payment["target_id"],
                    payment["due"],
                    payment["paid_on"],
                    payment["amount_cents"],
                ),
            ),
        },
    }


def _by_id(items: Any) -> list[dict[str, Any]]:
    return sorted(items, key=lambda item: item["id"])


def _cents(amount: engine.Money | None) -> int | None:
    return None if amount is None else amount.cents


def _schedule(schedule: engine.PaySchedule) -> dict[str, Any]:
    if isinstance(schedule, engine.Weekly):
        return {"type": "weekly", "anchor": schedule.anchor.isoformat()}
    if isinstance(schedule, engine.Biweekly):
        return {"type": "biweekly", "anchor": schedule.anchor.isoformat()}
    if isinstance(schedule, engine.SemiMonthly):
        return {
            "type": "semi_monthly",
            "first_day": schedule.first_day,
            "second_day": schedule.second_day,
        }
    if isinstance(schedule, engine.Monthly):
        return {"type": "monthly", "day": schedule.day}
    raise TypeError(f"no canonical form for pay schedule {type(schedule).__name__}")


def _recurrence(recurrence: engine.BillRecurrence) -> dict[str, Any]:
    if isinstance(recurrence, engine.OneTime):
        return {"type": "one_time", "due": recurrence.due.isoformat()}
    if isinstance(recurrence, engine.EveryNMonths):
        return {
            "type": "every_n_months",
            "first_due": recurrence.first_due.isoformat(),
            "months": recurrence.months,
        }
    raise TypeError(f"no canonical form for bill recurrence {type(recurrence).__name__}")


# --- The snapshot: a plan's exact inputs, for replay (ADR 0020) -----------------

SNAPSHOT_FORMAT = 1


def snapshot(
    state: engine.FinancialState, paycheck: engine.Paycheck, as_of: date
) -> dict[str, Any]:
    """The exact inputs of ``plan_paycheck(state, paycheck, as_of)``, as JSON-ready data.

    Collections keep their order. Payments due on or before the pay date are left
    out: the planner never reads them.
    """
    return {
        "format": SNAPSHOT_FORMAT,
        "as_of": as_of.isoformat(),
        "paycheck": {
            "source_id": paycheck.source_id,
            "pay_date": paycheck.pay_date.isoformat(),
            "expected_cents": paycheck.expected_amount.cents,
            "actual_cents": _cents(paycheck.actual_amount),
        },
        "state": {
            "available_balance_cents": state.available_balance.cents,
            "no_deadline_goal_share_bps": state.no_deadline_goal_share_bps,
            "income_sources": [
                {
                    "id": source.id,
                    "name": source.name,
                    "expected_cents": source.expected_amount.cents,
                    "schedule": _schedule(source.schedule),
                }
                for source in state.income_sources
            ],
            "bills": [
                {
                    "id": bill.id,
                    "name": bill.name,
                    "amount_cents": bill.amount.cents,
                    "priority": bill.priority,
                    "recurrence": _recurrence(bill.recurrence),
                }
                for bill in state.bills
            ],
            "essentials": [
                {
                    "id": item.id,
                    "name": item.name,
                    "amount_per_period_cents": item.amount_per_period.cents,
                }
                for item in state.essentials
            ],
            "debts": [
                {
                    "id": debt.id,
                    "name": debt.name,
                    "balance_cents": debt.balance.cents,
                    "apr_bps": debt.apr_bps,
                    "minimum_payment_cents": debt.minimum_payment.cents,
                    "due_day": debt.due_day,
                }
                for debt in state.debts
            ],
            "goals": [
                {
                    "id": goal.id,
                    "name": goal.name,
                    "kind": goal.kind.value,
                    "target_cents": goal.target.cents,
                    "current_cents": goal.current.cents,
                    "priority": goal.priority,
                    "deadline": None if goal.deadline is None else goal.deadline.isoformat(),
                }
                for goal in state.goals
            ],
            "reserves": [
                {
                    "kind": reserve.kind.value,
                    "target_id": reserve.target_id,
                    "amount_cents": reserve.amount.cents,
                }
                for reserve in state.reserves
            ],
            "payments": [
                {
                    "kind": payment.kind.value,
                    "target_id": payment.target_id,
                    "due": payment.due.isoformat(),
                    "paid_on": payment.paid_on.isoformat(),
                    "amount_cents": payment.amount.cents,
                }
                for payment in state.payments
                if payment.due > paycheck.pay_date
            ],
        },
    }


def from_snapshot(
    document: dict[str, Any],
) -> tuple[engine.FinancialState, engine.Paycheck, date]:
    """The state, paycheck and ``as_of`` a snapshot holds, rebuilt as engine objects.

    Raises ``ValueError`` for a format it does not know.
    """
    if document.get("format") != SNAPSHOT_FORMAT:
        raise ValueError(f"unknown snapshot format {document.get('format')!r}")
    paycheck = document["paycheck"]
    state = document["state"]
    return (
        engine.FinancialState(
            available_balance=engine.Money(state["available_balance_cents"]),
            no_deadline_goal_share_bps=state["no_deadline_goal_share_bps"],
            income_sources=tuple(
                engine.IncomeSource(
                    id=item["id"],
                    name=item["name"],
                    schedule=_from_schedule(item["schedule"]),
                    expected_amount=engine.Money(item["expected_cents"]),
                )
                for item in state["income_sources"]
            ),
            bills=tuple(
                engine.Bill(
                    id=item["id"],
                    name=item["name"],
                    amount=engine.Money(item["amount_cents"]),
                    recurrence=_from_recurrence(item["recurrence"]),
                    priority=item["priority"],
                )
                for item in state["bills"]
            ),
            essentials=tuple(
                engine.EssentialExpense(
                    id=item["id"],
                    name=item["name"],
                    amount_per_period=engine.Money(item["amount_per_period_cents"]),
                )
                for item in state["essentials"]
            ),
            debts=tuple(
                engine.Debt(
                    id=item["id"],
                    name=item["name"],
                    balance=engine.Money(item["balance_cents"]),
                    apr_bps=item["apr_bps"],
                    minimum_payment=engine.Money(item["minimum_payment_cents"]),
                    due_day=item["due_day"],
                )
                for item in state["debts"]
            ),
            goals=tuple(
                engine.Goal(
                    id=item["id"],
                    name=item["name"],
                    kind=engine.GoalKind(item["kind"]),
                    target=engine.Money(item["target_cents"]),
                    current=engine.Money(item["current_cents"]),
                    priority=item["priority"],
                    deadline=_from_date(item["deadline"]),
                )
                for item in state["goals"]
            ),
            reserves=tuple(
                engine.Reserve(
                    kind=engine.ReserveKind(item["kind"]),
                    target_id=item["target_id"],
                    amount=engine.Money(item["amount_cents"]),
                )
                for item in state["reserves"]
            ),
            payments=tuple(
                engine.Payment(
                    kind=engine.PaymentKind(item["kind"]),
                    target_id=item["target_id"],
                    due=date.fromisoformat(item["due"]),
                    paid_on=date.fromisoformat(item["paid_on"]),
                    amount=engine.Money(item["amount_cents"]),
                )
                for item in state["payments"]
            ),
        ),
        engine.Paycheck(
            source_id=paycheck["source_id"],
            pay_date=date.fromisoformat(paycheck["pay_date"]),
            expected_amount=engine.Money(paycheck["expected_cents"]),
            actual_amount=(
                None if paycheck["actual_cents"] is None else engine.Money(paycheck["actual_cents"])
            ),
        ),
        date.fromisoformat(document["as_of"]),
    )


def _from_date(value: str | None) -> date | None:
    return None if value is None else date.fromisoformat(value)


def _from_schedule(document: dict[str, Any]) -> engine.PaySchedule:
    match document["type"]:
        case "weekly":
            return engine.Weekly(date.fromisoformat(document["anchor"]))
        case "biweekly":
            return engine.Biweekly(date.fromisoformat(document["anchor"]))
        case "semi_monthly":
            return engine.SemiMonthly(document["first_day"], document["second_day"])
        case "monthly":
            return engine.Monthly(document["day"])
    raise ValueError(f"unknown pay schedule {document['type']!r}")


def _from_recurrence(document: dict[str, Any]) -> engine.BillRecurrence:
    match document["type"]:
        case "one_time":
            return engine.OneTime(date.fromisoformat(document["due"]))
        case "every_n_months":
            return engine.EveryNMonths(
                date.fromisoformat(document["first_due"]), document["months"]
            )
    raise ValueError(f"unknown bill recurrence {document['type']!r}")
