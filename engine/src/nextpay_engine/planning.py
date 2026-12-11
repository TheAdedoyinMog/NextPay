"""plan_paycheck: the priority waterfall for one paycheck (ADR 0002, ADR 0003).

The money to plan with is the available balance plus this paycheck, minus
everything already reserved. Tiers are funded in order; each asks for what its
targets need from this paycheck, and the money is handed out request by request
until it runs out. Whatever is left is Safe to Spend, never below $0.

Tiers (each a function from the plan context to its ordered requests):
  1. Bills: each bill's next due date that is not fully paid, less what is
     already paid toward it, split across the paychecks before it (ADR 0018).
  2. Essentials: prorated by the days until the next paycheck.
  3. Debt minimums: the next one not fully paid, split like a bill.
  4. Emergency fund: what it still needs, split across the paychecks before its
     target date (rounded up). A date that has passed moves forward in fixed
     6-month steps (ADR 0022).
  5. Goals: those with a deadline by priority, then deadline, each split across
     the paychecks before it (rounded up); then a share of what is left for
     goals with no deadline, or whose deadline has passed.

Goals are always taken in one order, ``goal_order``, so a plan never depends on
the order of its inputs (ADR 0021).

Every allocation carries its ``Basis``: a reason code and the facts behind the
amount, which ``explanations`` turns into English. Each goal also gets a
projected completion date: this paycheck at what it actually put in, and every
later paycheck at what an expected-amount paycheck would put in (ADR 0023).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from enum import StrEnum
from functools import cached_property
from itertools import groupby

from nextpay_engine.dates import require_date
from nextpay_engine.domain import (
    Debt,
    Goal,
    GoalKind,
    Paycheck,
    Payment,
    PaymentKind,
    ReserveKind,
    emergency_fund_effective_target,
    paycheck_timeline,
)
from nextpay_engine.money import Money
from nextpay_engine.state import FinancialState

# Longer than any gap between two paydays of one schedule (at most 33 days: a
# 31-day month plus a 2-day weekend rollback at its start), so a
# window this wide on either side of a payday always holds the neighbouring ones.
_PAYDAY_LOOKAROUND = timedelta(days=62)

_BPS_WHOLE = 10_000  # basis points in 100%

# How far ahead a goal's completion date is projected; past this it is "not in sight".
_PROJECTION_HORIZON = timedelta(days=3653)  # ten years


class Tier(StrEnum):
    """Waterfall tiers, in funding order. Values are stable strings for storage."""

    BILL = "bill"
    ESSENTIAL = "essential"
    DEBT_MINIMUM = "debt_minimum"
    EMERGENCY_FUND = "emergency_fund"
    GOAL = "goal"


class Reason(StrEnum):
    """Why a target asked for money. Values are stable strings for storage."""

    BILL_DUE = "bill_due"
    ESSENTIAL = "essential"
    ESSENTIAL_PRORATED = "essential_prorated"  # covers only part of a pay period
    DEBT_MINIMUM = "debt_minimum"
    DEBT_PAYOFF = "debt_payoff"  # the minimum is capped at what is left on the debt
    EMERGENCY_FUND = "emergency_fund"
    # Its target date passed, so it is paced to a later one (ADR 0022).
    EMERGENCY_FUND_DATE_PASSED = "emergency_fund_date_passed"
    GOAL_DEADLINE = "goal_deadline"
    GOAL_NO_DEADLINE = "goal_no_deadline"
    GOAL_DEADLINE_PASSED = "goal_deadline_passed"


@dataclass(frozen=True, slots=True)
class Basis:
    """The facts behind an allocation's request, for explaining it.

    Which facts are set depends on ``reason``:

    - ``total``: the bill amount, the debt minimum (or what is left on the debt),
      the essential's amount per period, or the goal's target.
    - ``set_aside``: already reserved for the bill or debt, or the goal's progress.
    - ``due``: when the bill or debt minimum is due, or the goal's deadline.
    - ``paychecks``: the paychecks the need is split across, this one included.
    - ``days_covered`` and ``days_in_period``: for essentials.
    - ``share_bps``: for goals sharing the leftover money.
    - ``paid`` and ``paid_on``: for a bill or debt, what is already paid toward
      ``due``, and the date of the latest of those payments (ADR 0018).
    - ``paid_ahead``, ``paid_through`` and ``paid_ahead_on``: how many earlier
      occurrences were skipped because they are fully paid, the last one's due
      date, and the date of the latest payment toward them.
    """

    reason: Reason
    name: str
    total: Money
    set_aside: Money = field(default_factory=Money.zero)
    due: date | None = None
    paychecks: int | None = None
    days_covered: int | None = None
    days_in_period: int | None = None
    share_bps: int | None = None
    paid: Money = field(default_factory=Money.zero)
    paid_on: date | None = None
    paid_ahead: int = 0
    paid_through: date | None = None
    paid_ahead_on: date | None = None


class GoalStatus(StrEnum):
    """Where a goal stands after a plan. Values are stable strings for storage."""

    COMPLETE = "complete"  # nothing left to save, counting this paycheck
    ON_TRACK = "on_track"  # projected to finish before its deadline
    BEHIND = "behind"  # projected to finish on or after its deadline, or not at all
    NO_DEADLINE = "no_deadline"
    DEADLINE_PASSED = "deadline_passed"  # passed, or before this paycheck could help


@dataclass(frozen=True, slots=True)
class GoalProjection:
    """When one goal would be reached: this paycheck at ``contribution``, every later
    paycheck at ``rate`` (ADR 0023).

    ``rate`` is what this paycheck would have put toward the goal at its expected
    amount, so one short (or large) paycheck does not stand for every paycheck to
    come. Without a recorded actual amount it equals ``contribution``.

    ``projected_date`` is the payday on the shared timeline that would finish the
    goal: this one if it finishes it now; None if it was already reached, nothing
    goes toward it, or it would take more than ten years.
    """

    goal_id: str
    name: str
    deadline: date | None
    contribution: Money
    still_needed: Money
    projected_date: date | None
    status: GoalStatus
    rate: Money

    @property
    def suggested_deadline(self) -> date | None:
        """The date to suggest when the goal is behind or its deadline has passed."""
        if self.status in (GoalStatus.BEHIND, GoalStatus.DEADLINE_PASSED):
            return self.projected_date
        return None


@dataclass(frozen=True, slots=True)
class Allocation:
    """One line of a plan: what a target asked for from this paycheck, and what it got."""

    tier: Tier
    target_id: str
    requested: Money
    funded: Money
    basis: Basis

    @property
    def reason(self) -> Reason:
        return self.basis.reason

    @property
    def shortfall(self) -> Money:
        return self.requested - self.funded

    @property
    def is_underfunded(self) -> bool:
        return self.funded < self.requested

    @property
    def is_shortfall(self) -> bool:
        """An underfunded bill, essential, or debt minimum (ADR 0023). A goal or the
        emergency fund getting less is not a shortfall: it just takes longer."""
        return self.is_underfunded and self.tier in _PROTECTED_TIERS


@dataclass(frozen=True, slots=True)
class PlanResult:
    """The plan for one paycheck.

    ``reserve_deficit`` is how far reserves exceed the money on hand (normally $0);
    when it is positive, nothing can be funded. An underfunded bill is a red alert.
    """

    paycheck: Paycheck
    as_of: date
    next_pay_date: date
    allocations: tuple[Allocation, ...]
    safe_to_spend: Money
    reserve_deficit: Money
    goal_projections: tuple[GoalProjection, ...]

    @property
    def underfunded(self) -> tuple[Allocation, ...]:
        """Every line that got less than it asked for, goals included."""
        return tuple(allocation for allocation in self.allocations if allocation.is_underfunded)

    @property
    def shortfalls(self) -> tuple[Allocation, ...]:
        """The bills, essentials, and debt minimums that got less than they need."""
        return tuple(allocation for allocation in self.allocations if allocation.is_shortfall)


def plan_paycheck(state: FinancialState, paycheck: Paycheck, as_of: date) -> PlanResult:
    """Allocate one paycheck through the waterfall.

    ``as_of`` is "today", passed in because the engine never reads the clock. All
    period math runs from ``paycheck.pay_date``; ``as_of`` decides whether a goal's
    deadline has already passed.
    Raises ``ValueError`` if the paycheck's source is not in ``state``.
    """
    require_date(as_of, "as_of")
    state.income_source(paycheck.source_id)
    context = _Context(state, paycheck, as_of)

    pool = state.available_balance + paycheck.amount - state.total_reserved()
    allocations, safe_to_spend = _allocate(context, pool)
    # Later paychecks are assumed to be the expected amount (ADR 0023): what this
    # paycheck would fund at its expected amount is the rate for the projections.
    expected = paycheck.expected_amount
    rate_allocations = allocations
    if paycheck.amount != expected:
        expected_pool = state.available_balance + expected - state.total_reserved()
        rate_allocations, _ = _allocate(context, expected_pool)

    return PlanResult(
        paycheck=paycheck,
        as_of=as_of,
        next_pay_date=context.next_pay_date,
        allocations=allocations,
        safe_to_spend=safe_to_spend,
        reserve_deficit=max(-pool, Money.zero()),
        goal_projections=tuple(
            _project(context, goal, _saved(allocations, goal), _saved(rate_allocations, goal))
            for goal in sorted(state.goals, key=goal_order)
        ),
    )


def goal_order(goal: Goal) -> tuple[int, bool, date, str]:
    """The one order goals are taken in: priority, then deadline (none last), then id
    (ADR 0021)."""
    return (goal.priority, goal.deadline is None, goal.deadline or date.max, goal.id)


def _allocate(context: "_Context", pool: Money) -> tuple[tuple[Allocation, ...], Money]:
    """The waterfall over ``pool``: every funded line, and what is left (Safe to Spend)."""
    remaining = max(pool, Money.zero())
    allocations: list[Allocation] = []

    def fund(requests: Iterable[_Request]) -> None:
        nonlocal remaining
        for request in requests:
            if not request.amount.is_positive():
                continue
            funded = min(request.amount, remaining)
            remaining -= funded
            allocations.append(
                Allocation(request.tier, request.target_id, request.amount, funded, request.basis)
            )

    for tier in _WATERFALL:
        fund(tier(context))
    # The leftover share depends on what every tier above left, so it is funded last.
    fund(_leftover_goal_requests(context, remaining))
    return tuple(allocations), remaining


def _saved(allocations: Iterable[Allocation], goal: Goal) -> Money:
    """What ``allocations`` put toward ``goal``."""
    return sum(
        (a.funded for a in allocations if a.tier in _SAVINGS_TIERS and a.target_id == goal.id),
        Money.zero(),
    )


@dataclass(frozen=True, slots=True)
class _Request:
    tier: Tier
    target_id: str
    amount: Money
    basis: Basis


class _Context:
    """Timeline facts about the paycheck being planned, computed once per plan."""

    def __init__(self, state: FinancialState, paycheck: Paycheck, as_of: date) -> None:
        self.state = state
        self.paycheck = paycheck
        self.as_of = as_of
        self._position = _timeline_position(paycheck)

        pay_date = paycheck.pay_date
        nearby = paycheck_timeline(state.income_sources, pay_date, pay_date + _PAYDAY_LOOKAROUND)
        self.next_pay_date = min(
            (p for p in nearby if _timeline_position(p) > self._position),
            key=_timeline_position,
        ).pay_date

        # Essentials are amounts per pay period of the primary (largest) income source.
        primary = min(state.income_sources, key=lambda s: (-s.expected_amount.cents, s.id))
        primary_paydays = primary.schedule.dates_between(
            pay_date - _PAYDAY_LOOKAROUND, pay_date + _PAYDAY_LOOKAROUND
        )
        period_start = max(day for day in primary_paydays if day <= pay_date)
        period_end = min(day for day in primary_paydays if day > pay_date)
        self.days_until_next = (self.next_pay_date - pay_date).days
        self.days_in_period = (period_end - period_start).days

    def paychecks_until(self, due: date) -> int:
        """This paycheck plus every later one on the shared timeline before ``due``.

        A paycheck that lands on the due date does not count toward it.
        """
        upcoming = paycheck_timeline(
            self.state.income_sources, self.paycheck.pay_date, due - timedelta(days=1)
        )
        return 1 + sum(1 for p in upcoming if _timeline_position(p) > self._position)

    @cached_property
    def later_paydays(self) -> tuple[date, ...]:
        """Pay dates of every later paycheck on the shared timeline, ten years ahead."""
        pay_date = self.paycheck.pay_date
        timeline = paycheck_timeline(
            self.state.income_sources, pay_date, pay_date + _PROJECTION_HORIZON
        )
        return tuple(p.pay_date for p in timeline if _timeline_position(p) > self._position)

    def is_overdue(self, goal: Goal) -> bool:
        """Whether ``goal``'s deadline has passed, or comes before this paycheck can help.

        A paycheck that lands on the deadline does not count toward it, as with bills.
        """
        deadline = goal.deadline
        return deadline is not None and (
            deadline < self.as_of or deadline <= self.paycheck.pay_date
        )


def _project(ctx: _Context, goal: Goal, contribution: Money, rate: Money) -> GoalProjection:
    """Project ``goal`` forward: this paycheck at ``contribution``, each later one at
    ``rate`` (ADR 0023)."""
    need = goal.target - goal.current
    still_needed = max(need - contribution, Money.zero())
    projected: date | None = None
    if contribution.is_positive() and not still_needed.is_positive():
        projected = ctx.paycheck.pay_date
    elif still_needed.is_positive() and rate.is_positive():
        later = -(-still_needed.cents // rate.cents)  # ceiling division
        if later - 1 < len(ctx.later_paydays):
            projected = ctx.later_paydays[later - 1]

    if not still_needed.is_positive():
        status = GoalStatus.COMPLETE
    elif goal.deadline is None:
        status = GoalStatus.NO_DEADLINE
    elif ctx.is_overdue(goal):
        status = GoalStatus.DEADLINE_PASSED
    elif projected is not None and projected < goal.deadline:
        status = GoalStatus.ON_TRACK
    else:
        status = GoalStatus.BEHIND
    return GoalProjection(
        goal.id, goal.name, goal.deadline, contribution, still_needed, projected, status, rate
    )


def _timeline_position(paycheck: Paycheck) -> tuple[date, str]:
    """Order on the shared timeline: by date, then source id (as paycheck_timeline)."""
    return paycheck.pay_date, paycheck.source_id


# --- Tiers ------------------------------------------------------------------


def _bill_requests(ctx: _Context) -> tuple[_Request, ...]:
    """Each bill's share of its next unpaid occurrence, most important bill first.

    Bills have no principal: paying more than a bill covers that occurrence only.
    """
    keyed: list[tuple[tuple[int, date, str], _Request]] = []
    for bill in ctx.state.bills:

        def unpaid(paid: Money, amount: Money = bill.amount) -> Money:
            return max(amount - paid, Money.zero())

        occurrence = _next_unpaid(
            ctx, ctx.state.payments_for(PaymentKind.BILL, bill.id), bill.next_due_after, unpaid
        )
        if occurrence is None:
            continue
        reserved = ctx.state.reserved_for(ReserveKind.BILL, bill.id)
        need = occurrence.unpaid - reserved
        if not need.is_positive():
            continue
        paychecks = ctx.paychecks_until(occurrence.due)
        basis = occurrence.basis(Reason.BILL_DUE, bill.name, bill.amount, reserved, paychecks)
        request = _Request(Tier.BILL, bill.id, need.split(paychecks)[0], basis)
        keyed.append(((bill.priority, occurrence.due, bill.id), request))
    return tuple(request for _, request in sorted(keyed, key=lambda item: item[0]))


def _essential_requests(ctx: _Context) -> tuple[_Request, ...]:
    """Each essential, prorated by the days until the next paycheck (rounded up)."""
    whole_period = ctx.days_until_next >= ctx.days_in_period
    reason = Reason.ESSENTIAL if whole_period else Reason.ESSENTIAL_PRORATED
    return tuple(
        _Request(
            Tier.ESSENTIAL,
            item.id,
            item.amount_per_period.prorate(ctx.days_until_next, ctx.days_in_period),
            Basis(
                reason,
                item.name,
                item.amount_per_period,
                days_covered=ctx.days_until_next,
                days_in_period=ctx.days_in_period,
            ),
        )
        for item in sorted(ctx.state.essentials, key=lambda item: item.id)
    )


def _debt_minimum_requests(ctx: _Context) -> tuple[_Request, ...]:
    """Each debt's next unpaid minimum (capped at its balance), split like a bill,
    soonest due first.

    Paying more than the minimum is principal: it lowered the balance, and it does
    not pay a later minimum (ADR 0018).
    """
    keyed: list[tuple[tuple[date, str], _Request]] = []
    for debt in ctx.state.debts:

        def unpaid(paid: Money, debt: Debt = debt) -> Money:
            return min(max(debt.minimum_payment - paid, Money.zero()), debt.balance)

        occurrence = _next_unpaid(
            ctx, ctx.state.payments_for(PaymentKind.DEBT, debt.id), debt.next_due_after, unpaid
        )
        if occurrence is None:
            continue
        reserved = ctx.state.reserved_for(ReserveKind.DEBT, debt.id)
        need = occurrence.unpaid - reserved
        if not need.is_positive():
            continue
        paychecks = ctx.paychecks_until(occurrence.due)
        if debt.balance < debt.minimum_payment - occurrence.paid:
            # Paying off: less is left on the debt than is left of the minimum. The
            # balance already counts what was paid, so the line is just the balance.
            occurrence = replace(occurrence, paid=Money.zero(), paid_on=None)
            reason, total = Reason.DEBT_PAYOFF, debt.balance
        else:
            reason, total = Reason.DEBT_MINIMUM, debt.minimum_payment
        basis = occurrence.basis(reason, debt.name, total, reserved, paychecks)
        request = _Request(Tier.DEBT_MINIMUM, debt.id, need.split(paychecks)[0], basis)
        keyed.append(((occurrence.due, debt.id), request))
    return tuple(request for _, request in sorted(keyed, key=lambda item: item[0]))


@dataclass(frozen=True, slots=True)
class _Occurrence:
    """The occurrence of a bill or debt a plan reserves for, and what is paid around it."""

    due: date
    unpaid: Money
    paid: Money
    paid_on: date | None
    paid_ahead: int
    paid_through: date | None
    paid_ahead_on: date | None

    def basis(
        self, reason: Reason, name: str, total: Money, reserved: Money, paychecks: int
    ) -> Basis:
        return Basis(
            reason,
            name,
            total,
            reserved,
            self.due,
            paychecks,
            paid=self.paid,
            paid_on=self.paid_on,
            paid_ahead=self.paid_ahead,
            paid_through=self.paid_through,
            paid_ahead_on=self.paid_ahead_on,
        )


def _next_unpaid(
    ctx: _Context,
    payments: tuple[Payment, ...],
    next_due_after: Callable[[date], date | None],
    unpaid: Callable[[Money], Money],
) -> _Occurrence | None:
    """The first occurrence after this payday that is not fully paid (ADR 0018).

    ``unpaid`` says what is still owed on an occurrence, given what was paid toward
    it. Fully paid occurrences are skipped and counted. None when there is no later
    occurrence, or when the next one owes nothing without having been paid (a debt
    with nothing left on it).
    """
    due = next_due_after(ctx.paycheck.pay_date)
    skipped: int = 0
    through: date | None = None
    ahead_on: date | None = None
    while due is not None:
        matched = [payment for payment in payments if payment.due == due]
        paid = sum((payment.amount for payment in matched), Money.zero())
        last_paid_on = max((payment.paid_on for payment in matched), default=None)
        still_owed = unpaid(paid)
        if still_owed.is_positive():
            return _Occurrence(due, still_owed, paid, last_paid_on, skipped, through, ahead_on)
        if last_paid_on is None:
            return None
        # This ends: each skipped occurrence has a payment of its own.
        skipped, through = skipped + 1, due
        ahead_on = last_paid_on if ahead_on is None else max(ahead_on, last_paid_on)
        due = next_due_after(due)
    return None


def _emergency_fund_requests(ctx: _Context) -> tuple[_Request, ...]:
    """The emergency fund, paced to its target date like a goal with a deadline (ADR 0022).

    A target date that has passed, or is too soon to help, moves forward in fixed
    6-month steps (``emergency_fund_effective_target``); the line keeps the original
    date as ``due`` so the explanation can name both.
    """
    goal = ctx.state.emergency_goal
    if goal is None:
        return ()
    need = goal.target - goal.current
    if not need.is_positive():
        return ()
    assert goal.deadline is not None  # Goal requires one for the emergency fund (ADR 0022)
    if ctx.is_overdue(goal):
        reason = Reason.EMERGENCY_FUND_DATE_PASSED
        aim = emergency_fund_effective_target(goal.deadline, ctx.paycheck.pay_date, ctx.as_of)
    else:
        reason, aim = Reason.EMERGENCY_FUND, goal.deadline
    paychecks = ctx.paychecks_until(aim)
    basis = Basis(reason, goal.name, goal.target, goal.current, goal.deadline, paychecks)
    return (_Request(Tier.EMERGENCY_FUND, goal.id, need.prorate(1, paychecks), basis),)


def _goal_requests(ctx: _Context) -> tuple[_Request, ...]:
    """Each goal with a deadline still ahead: what it needs over the paychecks before it.

    Rounded up, so paying the share every paycheck finishes the goal on time.
    """
    keyed: list[tuple[tuple[int, bool, date, str], _Request]] = []
    for goal in ctx.state.goals:
        if goal.kind is GoalKind.EMERGENCY or goal.deadline is None or ctx.is_overdue(goal):
            continue
        need = goal.target - goal.current
        if not need.is_positive():
            continue
        paychecks = ctx.paychecks_until(goal.deadline)
        basis = Basis(
            Reason.GOAL_DEADLINE, goal.name, goal.target, goal.current, goal.deadline, paychecks
        )
        request = _Request(Tier.GOAL, goal.id, need.prorate(1, paychecks), basis)
        keyed.append((goal_order(goal), request))
    return tuple(request for _, request in sorted(keyed, key=lambda item: item[0]))


def _leftover_goal_requests(ctx: _Context, available: Money) -> tuple[_Request, ...]:
    """Goals with no deadline, or one that has passed: a share of what is left.

    The share is ``no_deadline_goal_share_bps`` of ``available``, the money left after
    every tier above. Goals take it in priority order; goals of equal priority split
    it evenly, and none takes more than it needs, passing the rest on.
    """
    goals = sorted(
        (
            goal
            for goal in ctx.state.goals
            if goal.kind is not GoalKind.EMERGENCY
            and (goal.deadline is None or ctx.is_overdue(goal))
            and goal.current < goal.target
        ),
        key=goal_order,
    )
    share_bps = ctx.state.no_deadline_goal_share_bps
    budget = available.prorate(share_bps, _BPS_WHOLE)
    requests: list[_Request] = []
    for _, group in groupby(goals, key=lambda goal: goal.priority):
        members = list(group)
        shares, budget = _share_evenly(
            budget, {goal.id: goal.target - goal.current for goal in members}
        )
        for goal in members:
            passed = goal.deadline is not None
            reason = Reason.GOAL_DEADLINE_PASSED if passed else Reason.GOAL_NO_DEADLINE
            basis = Basis(
                reason, goal.name, goal.target, goal.current, goal.deadline, share_bps=share_bps
            )
            requests.append(_Request(Tier.GOAL, goal.id, shares[goal.id], basis))
    return tuple(requests)


def _share_evenly(budget: Money, needs: dict[str, Money]) -> tuple[dict[str, Money], Money]:
    """Split ``budget`` evenly across ``needs``, never giving one more than it needs.

    One that needs less than its even part is filled and drops out, and the rest is
    split again among the others. Returns each share, in ``needs`` order, and what is
    left of the budget.
    """
    shares = dict.fromkeys(needs, Money.zero())
    open_ids = list(needs)
    while budget.is_positive() and open_ids:
        parts = dict(zip(open_ids, budget.split(len(open_ids)), strict=True))
        filled = [key for key in open_ids if needs[key] - shares[key] <= parts[key]]
        if not filled:
            for key in open_ids:
                shares[key] += parts[key]
            return shares, Money.zero()
        for key in filled:
            budget -= needs[key] - shares[key]
            shares[key] = needs[key]
            open_ids.remove(key)
    return shares, budget


_SAVINGS_TIERS = (Tier.EMERGENCY_FUND, Tier.GOAL)
# Their underfunding is a shortfall; savings that get less just take longer (ADR 0023).
_PROTECTED_TIERS = (Tier.BILL, Tier.ESSENTIAL, Tier.DEBT_MINIMUM)

_WATERFALL: tuple[Callable[[_Context], tuple[_Request, ...]], ...] = (
    _bill_requests,
    _essential_requests,
    _debt_minimum_requests,
    _emergency_fund_requests,
    _goal_requests,
)
