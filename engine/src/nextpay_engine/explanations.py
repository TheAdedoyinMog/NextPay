"""Plain-English explanations of a plan (US English).

Each sentence is built from the facts the planner records (``Allocation.basis``,
``GoalProjection``, ``PlanResult``), so the app can show these as they are or
build its own wording from the same reason codes.
"""

from datetime import date

from nextpay_engine.domain import emergency_fund_effective_target
from nextpay_engine.money import Money
from nextpay_engine.planning import (
    Allocation,
    Basis,
    GoalProjection,
    GoalStatus,
    PlanResult,
    Reason,
    Tier,
)

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# How each tier says what it did with the money.
_VERBS: dict[Tier, tuple[str, str]] = {
    Tier.BILL: ("reserved", "toward"),
    Tier.ESSENTIAL: ("set aside", "for"),
    Tier.DEBT_MINIMUM: ("reserved", "toward"),
    Tier.EMERGENCY_FUND: ("put", "toward"),
    Tier.GOAL: ("put", "toward"),
}
_SAVINGS_TIERS = (Tier.EMERGENCY_FUND, Tier.GOAL)


def explain_allocation(allocation: Allocation, plan: PlanResult) -> str:
    """Why ``allocation`` asked for what it did, and what happened if it fell short.

    "We reserved $400 toward Rent because the $800 bill is due Oct 20 and is split
    across the 2 paychecks before then."
    """
    basis = allocation.basis
    requested = _money(allocation.requested)
    if allocation.is_shortfall:
        sentence = f"{basis.name} needs {requested} from this paycheck {_why(basis, plan)}."
        covered = "Nothing" if allocation.funded.is_zero() else f"Only {_money(allocation.funded)}"
        sentence += f" {covered} could be covered, so you're {_money(allocation.shortfall)} short."
    elif allocation.is_underfunded:
        # Savings that get less are not short: they just take longer (ADR 0023).
        sentence = f"{basis.name}'s plan calls for {requested} {_why(basis, plan)}."
        if allocation.funded.is_zero():
            sentence += " This paycheck couldn't put anything toward it."
        else:
            sentence += f" This paycheck could put {_money(allocation.funded)} toward it."
    else:
        verb, preposition = _VERBS[allocation.tier]
        sentence = f"We {verb} {requested} {preposition} {basis.name} {_why(basis, plan)}."
    if basis.reason is Reason.EMERGENCY_FUND_DATE_PASSED:
        sentence += " Pick a new date to replace it."
    if basis.paid_ahead:
        sentence += f" {_paid_ahead(allocation.tier, basis, plan)}"
    return sentence


def explain_projection(projection: GoalProjection, plan: PlanResult) -> str:
    """When the goal would be reached, and against what date.

    This paycheck counts at what it put in; later ones at ``rate``, what an
    expected-amount paycheck puts in (ADR 0023). When the two differ, the sentence
    says so; when they are the same, it reads as it always has.
    """
    name, contribution = projection.name, projection.contribution
    when = projection.projected_date
    if projection.status is GoalStatus.COMPLETE:
        if contribution.is_positive():
            return f"This paycheck finishes {name}."
        return f"{name} is fully funded."
    if projection.rate != contribution:
        if contribution.is_positive():
            opening = f"This paycheck put {_money(contribution)} toward {name}. "
        else:
            opening = f"Nothing went toward {name} this paycheck. "
        subject, rate, pace = (
            "it",
            f"{_money(projection.rate)} a paycheck after this",
            projection.rate,
        )
    else:
        opening, subject, rate, pace = "", name, f"{_money(contribution)} a paycheck", contribution
    if projection.status is GoalStatus.DEADLINE_PASSED:
        passed = projection.deadline
        assert passed is not None
        overdue = f"{name}'s date ({_date(passed, plan)}) {_overdue(passed, plan)}."
        if when is None:
            return f"{opening}{overdue} Pick a new date to put it back on a schedule."
        return (
            f"{opening}{overdue} At {rate} it would be reached by {_date(when, plan)}; "
            "consider that as its new date."
        )

    if when is not None:
        progress = f"At {rate}, {subject} will be reached by {_date(when, plan)}"
    elif pace.is_positive():
        progress = f"At {rate}, {subject} is more than ten years away"
    elif opening:
        progress = "Nothing more is expected to go toward it"
    else:
        progress = f"Nothing went toward {name} this paycheck"
    progress = opening + progress
    if projection.deadline is None:
        return f"{progress}."
    deadline = _date(projection.deadline, plan)
    if projection.status is GoalStatus.ON_TRACK:
        return f"{progress}, ahead of its deadline of {deadline}."
    if when is None:
        return f"{progress}, so it will miss its deadline of {deadline}."
    suggested = _date(when, plan)
    return (
        f"{progress}, which misses its deadline of {deadline}. Consider moving it to {suggested}."
    )


def explain_plan(plan: PlanResult) -> str:
    """The Safe to Spend line, and what to watch if the paycheck fell short."""
    if plan.reserve_deficit.is_positive():
        return (
            f"You've set aside {_money(plan.reserve_deficit)} more than you have, so nothing "
            "could be planned from this paycheck. Check your balance and what's set aside."
        )
    if plan.safe_to_spend.is_positive():
        return f"Safe to Spend is {_money(plan.safe_to_spend)}: what's left after everything above."
    short = plan.shortfalls
    if short:
        items = "1 item is" if len(short) == 1 else f"{len(short)} items are"
        sentence = f"Safe to Spend is $0: this paycheck can't cover everything, and {items} short."
        bills = [a.basis.name for a in short if a.tier is Tier.BILL]
        if bills:
            sentence += f" Bills not fully covered: {', '.join(bills)}."
        return sentence
    # Only savings got less: not a shortfall, they just take longer (ADR 0023).
    less = [a.basis.name for a in plan.underfunded]
    if not less:
        return "Safe to Spend is $0: everything above used the whole paycheck."
    if len(less) == 1:
        return (
            "Safe to Spend is $0: everything left went to your goals, and "
            f"{less[0]} got less than its plan this time."
        )
    return (
        "Safe to Spend is $0: everything left went to your goals, and "
        f"{len(less)} goals got less than their plan this time: {', '.join(less)}."
    )


# --- Reasons ----------------------------------------------------------------


def _why(basis: Basis, plan: PlanResult) -> str:
    total = _money(basis.total)
    match basis.reason:
        case Reason.BILL_DUE:
            return _due(f"the {total} bill", basis, plan)
        case Reason.DEBT_MINIMUM:
            return _due(f"the {total} minimum payment", basis, plan)
        case Reason.DEBT_PAYOFF:
            return _due(f"the last {total} you owe", basis, plan)
        case Reason.ESSENTIAL:
            return "to cover this pay period"
        case Reason.ESSENTIAL_PRORATED:
            assert basis.days_covered is not None and basis.days_in_period is not None
            days = _plural(basis.days_covered, "day")
            return (
                f"to cover the {days} until your next paycheck, "
                f"at {total} per {basis.days_in_period}-day pay period"
            )
        case Reason.EMERGENCY_FUND if basis.paychecks is not None and basis.due is not None:
            # Paced to its target date (ADR 0022).
            return (
                f"because {_still_needed(basis)} needed by {_date(basis.due, plan)}, "
                f"{_spread(basis.paychecks)}"
            )
        case Reason.EMERGENCY_FUND_DATE_PASSED:
            assert basis.due is not None and basis.paychecks is not None
            aim = emergency_fund_effective_target(basis.due, plan.paycheck.pay_date, plan.as_of)
            return (
                f"because {_still_needed(basis)} needed; its date ({_date(basis.due, plan)}) "
                f"{_overdue(basis.due, plan)}, so it is now aimed at {_date(aim, plan)}, "
                f"{_spread(basis.paychecks)}"
            )
        case Reason.EMERGENCY_FUND:
            # Plans stored before engine 0.4.0: the whole gap, all at once.
            progress = f" ({_money(basis.set_aside)} saved so far)" if basis.set_aside else ""
            return f"to reach its {total} target{progress}"
        case Reason.GOAL_DEADLINE:
            assert basis.due is not None and basis.paychecks is not None
            return (
                f"because {_still_needed(basis)} needed by {_date(basis.due, plan)}, "
                f"{_spread(basis.paychecks)}"
            )
        case Reason.GOAL_NO_DEADLINE:
            return _leftover_share(basis)
        case Reason.GOAL_DEADLINE_PASSED:
            assert basis.due is not None
            return (
                f"{_leftover_share(basis)}, since its date ({_date(basis.due, plan)}) "
                f"{_overdue(basis.due, plan)}"
            )


def _still_needed(basis: Basis) -> str:
    """ "$750 of its $1,000 is still", or "its $1,000 is" when nothing is saved yet."""
    total = _money(basis.total)
    if basis.set_aside:
        return f"{_money(basis.total - basis.set_aside)} of its {total} is still"
    return f"its {total} is"


def _due(subject: str, basis: Basis, plan: PlanResult) -> str:
    """ "because <subject> is due <date> and is split across the 2 paychecks before then"."""
    assert basis.due is not None and basis.paychecks is not None
    due = f"because {subject} is due {_date(basis.due, plan)}"
    if basis.paid or basis.set_aside:
        rest = "due before your next paycheck" if basis.paychecks == 1 else _spread(basis.paychecks)
        return f"{due}; with {_already(basis, plan)}, the rest is {rest}"
    if basis.paychecks == 1:
        return f"{due}, before your next paycheck"
    return f"{due} and is {_spread(basis.paychecks)}"


def _already(basis: Basis, plan: PlanResult) -> str:
    """ "$40 already paid on Nov 21 and $5 set aside", or either part alone (ADR 0018)."""
    set_aside = _money(basis.set_aside)
    if not basis.paid:
        return f"{set_aside} already set aside"
    assert basis.paid_on is not None
    paid = f"{_money(basis.paid)} already paid on {_date(basis.paid_on, plan)}"
    return f"{paid} and {set_aside} set aside" if basis.set_aside else paid


def _paid_ahead(tier: Tier, basis: Basis, plan: PlanResult) -> str:
    """What was skipped because it is already paid: "The Nov 25 bill was already paid on
    Nov 22." (ADR 0018)."""
    assert basis.paid_through is not None and basis.paid_ahead_on is not None
    through, on = _date(basis.paid_through, plan), _date(basis.paid_ahead_on, plan)
    if basis.paid_ahead > 1:
        return f"Everything due through {through} was already paid, most recently on {on}."
    what = "bill" if tier is Tier.BILL else "minimum payment"
    return f"The {through} {what} was already paid on {on}."


def _spread(paychecks: int) -> str:
    if paychecks == 1:
        return "before your next paycheck"
    return f"split across the {paychecks} paychecks before then"


def _leftover_share(basis: Basis) -> str:
    assert basis.share_bps is not None
    return (
        f"as its share of the {_percent(basis.share_bps)} of leftover money "
        "that goes to goals without a deadline"
    )


def _overdue(deadline: date, plan: PlanResult) -> str:
    return "has passed" if deadline < plan.as_of else "is too soon for this paycheck to help"


# --- Formatting -------------------------------------------------------------


def _money(amount: Money) -> str:
    """$400 for whole dollars, $66.67 otherwise."""
    text = str(amount)
    return text.removesuffix(".00")


def _date(day: date, plan: PlanResult) -> str:
    """Oct 20, with the year only when it differs from the paycheck's: Nov 20, 2027."""
    text = f"{_MONTHS[day.month - 1]} {day.day}"
    return text if day.year == plan.paycheck.pay_date.year else f"{text}, {day.year}"


def _percent(bps: int) -> str:
    whole, part = divmod(bps, 100)
    return f"{whole}%" if part == 0 else f"{whole}.{part:02d}".rstrip("0") + "%"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"
