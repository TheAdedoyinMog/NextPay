"""Replay (ADR 0020), end to end against PostgreSQL.

Plans are made through the API only, over several paydays and two users, then every
stored plan is replayed: its snapshot is run through the engine again and must give
exactly the rows that were stored. The cases cover what changes a plan's inputs
between paydays: commits, early and partial payments, a regenerated draft, a goal
deleted after its plan was committed, two jobs, an emergency fund, and a deadline
that has passed.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Allocation, PaycheckPlan, PlanStatus
from app.repositories.plans import PlanArchive, StoredPlan
from app.services.replay import ReplayStatus, replay, replay_all, report
from nextpay_engine import Tier

type Json = dict[str, Any]
type Headers = dict[str, str]
type Clock = Any  # conftest.FakeClock


def ok(response: Any, status: int = 200) -> Json:
    assert response.status_code == status, response.text
    return dict(response.json())


def at(clock: Clock, day: str) -> None:
    clock.now = datetime.fromisoformat(f"{day}T09:00:00").replace(tzinfo=UTC)


def plan(client: TestClient, headers: Headers, source: Json, pay_date: str) -> Json:
    response = client.post(
        "/plans", json={"income_source_id": source["id"], "pay_date": pay_date}, headers=headers
    )
    assert response.status_code in (200, 201), response.text
    return dict(response.json())


def balance(client: TestClient, headers: Headers, cents: int) -> None:
    ok(client.post("/balance-snapshots", json={"amount_cents": cents}, headers=headers), 201)


def create(client: TestClient, headers: Headers, path: str, body: Json) -> Json:
    return ok(client.post(path, json=body, headers=headers), 201)


def sign_in(client: TestClient, email: str) -> Headers:
    """A fresh access token: they last 15 minutes and these tests span weeks."""
    response = client.post(
        "/auth/login", json={"email": email, "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def ada_over_three_paydays(
    client: TestClient,
    ada: Headers,
    worked_example: Callable[[Headers], dict[str, Json]],
    clock: Clock,
) -> None:
    """The worked example: plan and commit Oct 2; pay the car loan early and half the
    rent; plan Oct 16 twice (a new balance supersedes the first draft) and commit;
    delete the camera; leave Oct 30 as a draft."""
    at(clock, "2026-10-02")
    headers = sign_in(client, "ada@example.com")
    world = worked_example(headers)
    job, rent, car, camera = world["job"], world["rent"], world["car"], world["camera"]
    balance(client, headers, 50_000)
    first = plan(client, headers, job, "2026-10-02")
    ok(client.post(f"/plans/{first['id']}/commit", headers=headers))

    at(clock, "2026-10-10")
    headers = sign_in(client, "ada@example.com")
    ok(
        client.post(
            f"/debts/{car['id']}/payments", json={"due_date": "2026-10-20"}, headers=headers
        ),
        201,
    )
    ok(
        client.post(
            f"/bills/{rent['id']}/payments",
            json={"due_date": "2026-10-20", "amount_cents": 40_000},
            headers=headers,
        ),
        201,
    )

    at(clock, "2026-10-16")
    headers = sign_in(client, "ada@example.com")
    balance(client, headers, 120_000)
    plan(client, headers, job, "2026-10-16")
    clock.advance(timedelta(minutes=5))  # a later balance, so it is the latest one
    balance(client, headers, 110_000)
    second = plan(client, headers, job, "2026-10-16")
    assert second["version"] == 2
    ok(client.post(f"/plans/{second['id']}/commit", headers=headers))
    response = client.delete(f"/goals/{camera['id']}", headers=headers)
    assert response.status_code == 204, response.text

    at(clock, "2026-10-30")
    headers = sign_in(client, "ada@example.com")
    balance(client, headers, 90_000)
    plan(client, headers, job, "2026-10-30")


def bob_with_two_jobs(client: TestClient, bob: Headers, clock: Clock) -> None:
    """Two jobs on different schedules, an emergency fund, a trip whose deadline has
    passed by the time it is planned, and a card minimum paid early."""
    at(clock, "2026-10-07")
    headers = sign_in(client, "bob@example.com")
    job = create(
        client,
        headers,
        "/income-sources",
        {
            "name": "Job",
            "expected_amount_cents": 150_000,
            "schedule": {"type": "biweekly", "anchor_date": "2026-10-09"},
        },
    )
    tutoring = create(
        client,
        headers,
        "/income-sources",
        {
            "name": "Tutoring",
            "expected_amount_cents": 40_000,
            "schedule": {
                "type": "semi_monthly",
                "first_day_of_month": 1,
                "second_day_of_month": 15,
            },
        },
    )
    for name, cents, priority, first_due in (
        ("Rent", 80_000, 1, "2026-11-01"),
        ("Phone", 9_000, 2, "2026-10-20"),
    ):
        create(
            client,
            headers,
            "/bills",
            {
                "name": name,
                "amount_cents": cents,
                "priority": priority,
                "first_due_date": first_due,
                "repeat_every_months": 1,
            },
        )
    create(
        client,
        headers,
        "/essential-expenses",
        {"name": "Groceries", "amount_per_period_cents": 20_000},
    )
    card = create(
        client,
        headers,
        "/debts",
        {
            "name": "Credit card",
            "balance_cents": 120_000,
            "apr_bps": 2499,
            "minimum_payment_cents": 3_500,
            "due_day": 25,
        },
    )
    for goal in (
        {
            "name": "Emergency fund",
            "kind": "emergency",
            "target_cents": 100_000,
            "current_cents": 25_000,
            "priority": 1,
            "deadline": None,
        },
        {
            "name": "Trip",
            "kind": "savings",
            "target_cents": 100_000,
            "current_cents": 40_000,
            "priority": 1,
            "deadline": "2026-10-14",
        },
    ):
        create(client, headers, "/goals", goal)

    at(clock, "2026-10-15")
    headers = sign_in(client, "bob@example.com")
    balance(client, headers, 30_000)
    first = plan(client, headers, tutoring, "2026-10-15")
    ok(client.post(f"/plans/{first['id']}/commit", headers=headers))
    ok(
        client.post(
            f"/debts/{card['id']}/payments", json={"due_date": "2026-10-25"}, headers=headers
        ),
        201,
    )

    at(clock, "2026-10-23")
    headers = sign_in(client, "bob@example.com")
    balance(client, headers, 20_000)
    plan(client, headers, job, "2026-10-23")


def test_every_stored_plan_replays_exactly(
    client: TestClient,
    ada: Headers,
    bob: Headers,
    worked_example: Callable[[Headers], dict[str, Json]],
    clock: Clock,
    db_session: Session,
) -> None:
    ada_over_three_paydays(client, ada, worked_example, clock)
    bob_with_two_jobs(client, bob, clock)

    stored = db_session.scalars(select(PaycheckPlan)).all()
    statuses = sorted(p.status for p in stored)
    assert len(stored) == 6
    assert PlanStatus.SUPERSEDED in statuses and PlanStatus.COMMITTED in statuses
    # Every new plan carries its snapshot (ADR 0020: instead of a CHECK).
    assert all(p.engine_input is not None for p in stored)

    # The camera was deleted after its lines were committed: they lost their goal id,
    # which only the snapshot still has.
    orphaned = db_session.scalars(
        select(Allocation).where(Allocation.tier == Tier.GOAL, Allocation.goal_id.is_(None))
    ).all()
    assert {line.name for line in orphaned} == {"Camera"}

    results = replay_all(PlanArchive(db_session))
    assert [(r.status, r.differences) for r in results] == [(ReplayStatus.MATCHES, ())] * 6
    summary, failed = report(results)
    assert not failed
    assert "matches:     6" in summary


def first_plan(
    client: TestClient,
    ada: Headers,
    worked_example: Callable[[Headers], dict[str, Json]],
    clock: Clock,
    db_session: Session,
) -> StoredPlan:
    """The worked example's Oct 2 plan, stored and read back."""
    at(clock, "2026-10-02")
    headers = sign_in(client, "ada@example.com")
    job = worked_example(headers)["job"]
    plan(client, headers, job, "2026-10-02")
    (stored,) = PlanArchive(db_session).every_plan()
    return stored


def test_a_changed_stored_number_is_a_failure_named_by_field(
    client: TestClient,
    ada: Headers,
    worked_example: Callable[[Headers], dict[str, Json]],
    clock: Clock,
    db_session: Session,
) -> None:
    stored = first_plan(client, ada, worked_example, clock, db_session)
    car = stored.allocations[2]
    car.funded_cents = 7_400
    db_session.flush()

    result = replay(stored)
    assert result.status is ReplayStatus.DIFFERS
    assert result.differences == (
        "allocations[2] (debt_minimum Car loan).funded_cents: 7400 -> 7500",
    )
    summary, failed = report([result])
    assert failed
    assert "funded_cents: 7400 -> 7500" in summary


def test_a_snapshot_that_does_not_match_its_hash_is_a_failure(
    client: TestClient,
    ada: Headers,
    worked_example: Callable[[Headers], dict[str, Json]],
    clock: Clock,
    db_session: Session,
) -> None:
    stored = first_plan(client, ada, worked_example, clock, db_session)
    document = stored.plan.engine_input
    assert document is not None
    rent = {**document["state"]["bills"][0], "amount_cents": 90_000}
    stored.plan.engine_input = {**document, "state": {**document["state"], "bills": [rent]}}
    db_session.flush()

    result = replay(stored)
    assert result.status is ReplayStatus.DIFFERS
    assert (
        result.differences[0] == "input_hash: the snapshot does not hash to the plan's input_hash"
    )
    assert "allocations[0] (bill Rent).requested_cents: 40000 -> 45000" in result.differences


def test_a_plan_from_an_older_engine_is_counted_not_failed(
    client: TestClient,
    ada: Headers,
    worked_example: Callable[[Headers], dict[str, Json]],
    clock: Clock,
    db_session: Session,
) -> None:
    stored = first_plan(client, ada, worked_example, clock, db_session)
    stored.plan.engine_version = "0.2.0"
    assert replay(stored).status is ReplayStatus.OLDER_ENGINE_MATCHES

    stored.allocations[2].funded_cents = 7_400
    result = replay(stored)
    assert result.status is ReplayStatus.OLDER_ENGINE_DIFFERS
    summary, failed = report([result])
    assert not failed
    assert "made by 0.2.0: 1 of 1 would plan differently now (expected)" in summary


def test_a_plan_from_before_snapshots_is_skipped_and_counted(
    client: TestClient,
    ada: Headers,
    worked_example: Callable[[Headers], dict[str, Json]],
    clock: Clock,
    db_session: Session,
) -> None:
    stored = first_plan(client, ada, worked_example, clock, db_session)
    stored.plan.engine_input = None
    db_session.flush()

    result = replay(stored)
    assert result.status is ReplayStatus.NO_SNAPSHOT
    summary, failed = report([result])
    assert not failed
    assert "no snapshot: 1 (made before ADR 0020; skipped)" in summary
