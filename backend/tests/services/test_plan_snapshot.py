"""The stored snapshot of a plan's inputs (ADR 0020): exact, ordered, and tied to the hash."""

import json
from dataclasses import replace
from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

import nextpay_engine as engine
from app.services.plan_inputs import from_snapshot, input_hash, snapshot

BASE = date(2026, 10, 2)
dates = st.dates(min_value=BASE - timedelta(days=300), max_value=BASE + timedelta(days=300))
cents = st.integers(min_value=0, max_value=1_000_000)
positive = st.builds(engine.Money, st.integers(min_value=1, max_value=1_000_000))
names = st.text(min_size=1, max_size=12).filter(str.strip)

schedules: st.SearchStrategy[engine.PaySchedule] = st.one_of(
    st.builds(engine.Weekly, dates),
    st.builds(engine.Biweekly, dates),
    st.sampled_from([engine.SemiMonthly(1, 15), engine.SemiMonthly(15, 31)]),
    st.builds(engine.Monthly, st.integers(min_value=1, max_value=31)),
)
recurrences: st.SearchStrategy[engine.BillRecurrence] = st.one_of(
    st.builds(engine.OneTime, dates),
    st.builds(engine.EveryNMonths, dates, st.sampled_from([1, 3, 12])),
)


@st.composite
def inputs(draw: st.DrawFn) -> tuple[engine.FinancialState, engine.Paycheck, date]:
    sources = tuple(
        engine.IncomeSource(f"s{i}", draw(names), draw(schedules), draw(positive))
        for i in range(draw(st.integers(min_value=1, max_value=3)))
    )
    bills = tuple(
        engine.Bill(
            f"b{i}", draw(names), draw(positive), draw(recurrences), draw(st.integers(1, 3))
        )
        for i in range(draw(st.integers(min_value=0, max_value=3)))
    )
    essentials = tuple(
        engine.EssentialExpense(f"e{i}", draw(names), draw(positive))
        for i in range(draw(st.integers(min_value=0, max_value=2)))
    )
    debts = tuple(
        engine.Debt(
            f"d{i}",
            draw(names),
            engine.Money(draw(cents)),
            draw(st.integers(min_value=0, max_value=3000)),
            engine.Money(draw(cents)),
            draw(st.integers(min_value=1, max_value=31)),
        )
        for i in range(draw(st.integers(min_value=0, max_value=2)))
    )
    goals = tuple(
        engine.Goal(
            f"g{i}",
            draw(names),
            draw(st.sampled_from([engine.GoalKind.SAVINGS, engine.GoalKind.PURCHASE])),
            draw(positive),
            engine.Money(draw(cents)),
            draw(st.integers(1, 3)),
            draw(st.none() | dates),
        )
        for i in range(draw(st.integers(min_value=0, max_value=3)))
    )
    targets = [(engine.ReserveKind.BILL, b.id) for b in bills] + [
        (engine.ReserveKind.GOAL, g.id) for g in goals
    ]
    reserves = tuple(
        engine.Reserve(kind, target, engine.Money(draw(cents)))
        for kind, target in (
            draw(st.lists(st.sampled_from(targets), max_size=3)) if targets else []
        )
    )
    payable = [(engine.PaymentKind.BILL, b.id) for b in bills] + [
        (engine.PaymentKind.DEBT, d.id) for d in debts
    ]
    payments = tuple(
        engine.Payment(kind, target, draw(dates), draw(dates), draw(positive))
        for kind, target in (
            draw(st.lists(st.sampled_from(payable), max_size=4)) if payable else []
        )
    )
    state = engine.FinancialState(
        engine.Money(draw(st.integers(min_value=-100_000, max_value=1_000_000))),
        sources,
        bills,
        essentials,
        debts,
        goals,
        reserves,
        draw(st.sampled_from([0, 2000, 10_000])),
        payments,
    )
    source = draw(st.sampled_from(sources))
    actual = draw(st.none() | st.builds(engine.Money, cents))
    paycheck = engine.Paycheck(source.id, draw(dates), source.expected_amount, actual)
    return state, paycheck, draw(dates)


def later_payments_only(state: engine.FinancialState, pay_date: date) -> engine.FinancialState:
    return replace(state, payments=tuple(p for p in state.payments if p.due > pay_date))


@given(inputs())
def test_a_snapshot_gives_back_exactly_what_the_engine_reads(
    case: tuple[engine.FinancialState, engine.Paycheck, date],
) -> None:
    state, paycheck, as_of = case
    # Stored as JSONB: it must survive JSON unchanged.
    document = json.loads(json.dumps(snapshot(state, paycheck, as_of)))
    assert from_snapshot(document) == (
        later_payments_only(state, paycheck.pay_date),
        paycheck,
        as_of,
    )


@given(inputs())
def test_a_snapshot_hashes_to_the_plans_input_hash(
    case: tuple[engine.FinancialState, engine.Paycheck, date],
) -> None:
    state, paycheck, as_of = case
    assert input_hash(*from_snapshot(snapshot(state, paycheck, as_of))) == input_hash(
        state, paycheck, as_of
    )


def test_a_snapshot_keeps_the_order_the_engine_was_given() -> None:
    # Goal projections follow the order of state.goals, so order is part of the plan.
    job = engine.IncomeSource("job", "Job", engine.Biweekly(BASE), engine.Money(150_000))
    goals = tuple(
        engine.Goal(
            goal_id,
            goal_id.title(),
            engine.GoalKind.SAVINGS,
            engine.Money(50_000),
            engine.Money(0),
            1,
        )
        for goal_id in ("trip", "bike", "laptop")
    )
    state = engine.FinancialState(engine.Money(0), (job,), goals=goals)
    paycheck = engine.Paycheck("job", BASE, job.expected_amount)
    document = snapshot(state, paycheck, BASE)
    assert [goal["id"] for goal in document["state"]["goals"]] == ["trip", "bike", "laptop"]
    assert from_snapshot(document)[0].goals == goals


def test_payments_due_on_or_before_the_payday_are_left_out() -> None:
    job = engine.IncomeSource("job", "Job", engine.Biweekly(BASE), engine.Money(150_000))
    rent = engine.Bill(
        "rent", "Rent", engine.Money(80_000), engine.EveryNMonths(date(2026, 1, 2)), 1
    )

    def paid(due: date) -> engine.Payment:
        return engine.Payment(engine.PaymentKind.BILL, "rent", due, date(2026, 9, 30), rent.amount)

    state = engine.FinancialState(
        engine.Money(0),
        (job,),
        (rent,),
        payments=(paid(date(2026, 9, 2)), paid(BASE), paid(date(2026, 11, 2))),
    )
    document = snapshot(state, engine.Paycheck("job", BASE, job.expected_amount), BASE)
    assert [p["due"] for p in document["state"]["payments"]] == ["2026-11-02"]


def test_an_unknown_format_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown snapshot format 2"):
        from_snapshot({"format": 2})
