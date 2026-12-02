from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from .core import (
    Base, Event, Notification, Segment, Transition, add_event, case_view,
    create_case, detail_view, sweep, transition,
)


FRIDAY = datetime(2026, 11, 27, 16)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def new(db, owner="Support", number="CS-1", **fields):
    return create_case(db, dict(title="Index refresh", number=number, owner=owner, **fields),
                       "demo", FRIDAY)


def update(db, case, at, observed=None, key="partner:42"):
    return add_event(db, case, "GTS", "Please validate the index.",
                     dict(action_required=True, suggested_owner="Support",
                          classification="ACTION REQUESTED", urgency="High"),
                     "demo", at, "partner feed", key, observed or at)


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_confirmation_links_source_time_and_freezes_completed_segments(db):
    case = new(db)
    transition(db, case, "GTS", "Investigate the stale index", "demo", FRIDAY + timedelta(hours=1))
    monday = FRIDAY + timedelta(days=3) - timedelta(hours=6)
    delayed = update(db, case, monday - timedelta(hours=1), monday)
    before = case_view(db, case, monday)
    assert before["age_seconds"] == 0
    assert before["cumulative_seconds"] == 3600
    transition(db, case, "Support", "Confirmed validation request", "demo", monday, delayed.id)
    current = detail_view(db, case, monday)
    assert current["age_seconds"] == 3600
    assert current["business_seconds"] == current["cumulative_seconds"] == 7200
    assert current["segments"][-1]["event_id"] == delayed.id
    assert current["transitions"][-1]["at"] == monday
    assert current["transitions"][-1]["effective_at"] == delayed.at
    assert len(current["notifications"]) == 3
    transition(db, case, "Support", "Validation passed", "demo", monday, resolve=True)
    later = case_view(db, case, monday + timedelta(days=1))
    assert later["status"] == "Resolved" and later["age_seconds"] == 0
    assert later["cumulative_seconds"] == before["cumulative_seconds"] + 3600


def test_support_clock_excludes_weekend_and_out_of_office_hours(db):
    case = new(db)
    current = case_view(db, case, datetime(2026, 11, 30, 11))
    assert current["business_seconds"] == 3 * 3600
    assert current["age_seconds"] == current["cumulative_seconds"] == 67 * 3600


def test_invalid_confirmations_leave_owner_and_clock_untouched(db):
    case = new(db)
    another = new(db, number="CS-2")
    clock = FRIDAY + timedelta(hours=3)
    foreign = update(db, another, FRIDAY)
    state = detail_view(db, case, clock)
    for owner, reason, actor, at, event_id in [
        ("Support", "No handoff", "demo", clock, None),
        ("GTS", "   ", "demo", clock, None),
        ("GTS", "Investigate", "river", clock, None),
        ("GTS", "Investigate", "demo", FRIDAY-timedelta(seconds=1), None),
        ("GTS", "Investigate", "demo", clock, foreign.id),
    ]:
        with pytest.raises(ValueError):
            transition(db, case, owner, reason, actor, at, event_id)
        assert detail_view(db, case, clock) == state
    old = update(db, case, FRIDAY + timedelta(minutes=5))
    transition(db, case, "GTS", "Partner investigation", "demo", clock)
    with pytest.raises(ValueError, match="predates"):
        transition(db, case, "Support", "Old request", "demo", clock, old.id)
    assert case.owner == "GTS"
    assert count(db, Transition) == 3
    assert count(db, Segment) == 2


def test_source_replay_never_starts_clock_or_duplicates_notification(db):
    case = new(db, owner="GTS")
    first = update(db, case, FRIDAY)
    assert update(db, case, FRIDAY).id == first.id
    assert count(db, Event) == count(db, Notification) == 1
    assert case.owner == "GTS" and count(db, Segment) == 0


@pytest.mark.parametrize("owner", ["Support", "GTS"])
def test_same_owner_review_is_audited_once_without_touching_clocks(db, owner):
    case = new(db, owner=owner)
    review_at = FRIDAY + timedelta(hours=2)
    event = add_event(db, case, "GTS", "Status check.", {
        "classification": "FYI", "suggested_owner": owner, "needs_review": True,
        "confidence": 0.45, "action_required": False,
    }, "demo", FRIDAY + timedelta(hours=1), "manual", "status:42", review_at)
    before = detail_view(db, case, review_at)
    review = transition(db, case, owner, "Reviewed; no handoff needed", "demo", review_at, event.id)
    assert review.event_id == event.id and review.at == review_at
    assert review.from_owner == review.to_owner == owner
    assert review.reason == "Reviewed; no handoff needed"
    with pytest.raises(ValueError, match="already been confirmed"):
        transition(db, case, owner, "Repeat", "demo", review_at, event.id)
    after = detail_view(db, case, review_at)
    assert after["segments"] == before["segments"]
    assert after["age_seconds"] == before["age_seconds"]
    assert len(after["transitions"]) == len(before["transitions"]) + 1


def test_sweep_per_segment_deduplication_and_sla_escalation(db):
    clock = FRIDAY + timedelta(hours=5)
    case = new(db, sla_at=clock + timedelta(hours=1))
    assert sweep(db, clock, {"demo": {"reminders": False}}) == 0
    assert sweep(db, clock, {}) == 2
    alerts = list(db.scalars(select(Notification)))
    assert all(a.severity == "High" for a in alerts)
    alerts[0].is_read = True
    assert sweep(db, clock, {}) == 0
    assert sweep(db, case.sla_at, {}) == 1
    assert db.scalar(select(Notification).where(Notification.severity == "Critical"))
    assert sweep(db, case.sla_at, {}) == 0
    transition(db, case, "GTS", "Escalating", "demo", clock)
    transition(db, case, "Support", "Partner replied", "demo", clock + timedelta(hours=1))
    assert sweep(db, clock + timedelta(hours=4), {}) == 0
    assert sweep(db, clock + timedelta(hours=5), {}) == 1
