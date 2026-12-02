from collections import Counter
from datetime import timedelta
from statistics import mean, median

from sqlalchemy import select

from .core import Event, Segment, Transition


def report(db, cases, prefs, clock):
    """Seven UTC calendar days. Never accumulate waiting intervals as Support delay."""
    ids = [row["id"] for row in cases]
    engineers = {row["id"]:row["engineer"] for row in cases}
    active = [row for row in cases if row["status"]=="Active"]
    action = [row for row in active if row["owner"]=="Support"]
    ages = [row["age_seconds"] for row in action]
    days = [(clock-timedelta(days=i)).date() for i in reversed(range(7))]
    updates, transitions, overdue = Counter(), Counter(), Counter()
    start = clock.replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=6)
    for at in db.scalars(select(Event.at).where(Event.case_id.in_(ids),Event.at>=start)):
        updates[at.date()] += 1
    for change in db.scalars(select(Transition).where(Transition.case_id.in_(ids),Transition.from_owner.is_not(None))):
        if change.from_owner!=change.to_owner:
            transitions[f"{change.from_owner} to {change.to_owner}"] += 1
    delays = []
    for seg in db.scalars(select(Segment).where(Segment.case_id.in_(ids))):
        hours = prefs.get(engineers[seg.case_id],{}).get("threshold_hours",4)
        crossed = seg.started_at+timedelta(hours=hours)
        end = seg.ended_at or clock
        if end >= crossed:
            overdue[crossed.date()] += 1
            delays.append((end-crossed).total_seconds())
    return dict(active=len(active),action_required=len(action),waiting=len(active)-len(action),
                average_age_seconds=mean(ages) if ages else 0,median_age_seconds=median(ages) if ages else 0,
                cumulative_actionable_seconds=sum(row["cumulative_seconds"] for row in cases),
                average_followup_delay_seconds=mean(delays) if delays else 0,
                responsible_teams=dict(Counter(row["owner"] for row in active)),handoffs=dict(transitions),
                trend=[dict(day=day.isoformat(),updates=updates[day],new_overdue_segments=overdue[day]) for day in days],
                threshold_basis="Current personal thresholds applied retrospectively; UTC dates.",
                measured_field_accuracy=None)
