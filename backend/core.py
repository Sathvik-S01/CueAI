"""Case lifecycle and follow-up clocks. All persisted timestamps are UTC."""

from datetime import datetime, time, timedelta, timezone
from typing import get_args
from uuid import uuid4

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index,
    String, Text, UniqueConstraint, select, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .analysis import Owner
from .case_links import instance_origin


class Base(DeclarativeBase):
    pass


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("priority IN ('P1','P2','P3','P4')"),
        CheckConstraint("status IN ('Active','Resolved')"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str] = mapped_column(Text)
    product: Mapped[str] = mapped_column(String(200))
    priority: Mapped[str] = mapped_column(String(2))
    engineer: Mapped[str] = mapped_column(String(100), index=True)
    group_name: Mapped[str] = mapped_column(String(200), index=True)
    owner: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16))
    sla_at: Mapped[datetime | None] = mapped_column(DateTime)
    source: Mapped[str] = mapped_column(String(100))
    servicenow_url: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("case_id", "source", "source_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    team: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    analysis: Mapped[dict] = mapped_column(JSON)
    actor: Mapped[str] = mapped_column(String(100))
    at: Mapped[datetime] = mapped_column(DateTime)
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    source: Mapped[str] = mapped_column(String(100))
    source_id: Mapped[str | None] = mapped_column(String(300))


class Transition(Base):
    __tablename__ = "transitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    from_owner: Mapped[str | None] = mapped_column(String(100))
    to_owner: Mapped[str] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(100))
    at: Mapped[datetime] = mapped_column(DateTime)
    effective_at: Mapped[datetime] = mapped_column(DateTime)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id"))
    status: Mapped[str] = mapped_column(String(16))


class Segment(Base):
    __tablename__ = "segments"
    __table_args__ = (
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at"),
        Index("one_open_segment", "case_id", unique=True,
              sqlite_where=text("ended_at IS NULL"), postgresql_where=text("ended_at IS NULL")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id"))


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    engineer: Mapped[str] = mapped_column(String(100), index=True)
    message: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str] = mapped_column(String(300), unique=True)


def _utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise ValueError("A valid timestamp is required")
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def _required(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required")
    return value.strip()


def _owner(value):
    if value not in get_args(Owner):
        raise ValueError("Unsupported ownership team")
    return value


def _rows(db, model, case):
    return list(db.scalars(select(model).where(model.case_id == case.id).order_by(model.id)))


def _fields(row):
    return {col.name: getattr(row, col.name) for col in row.__table__.columns}


def _notify(db, case, message, severity, created_at, key):
    db.add(Notification(case_id=case.id, engineer=case.engineer, message=message, severity=severity,
                        created_at=created_at, is_read=False, dedupe_key=f"{case.id}:{key}"))


def create_case(db: Session, data: dict, actor: str, now: datetime) -> Case:
    now = _utc(now)
    actor = _required(actor, "Actor")
    priority = str(data.get("priority", "P3")).upper()
    if priority not in {"P1", "P2", "P3", "P4"}:
        raise ValueError("Priority must be P1, P2, P3 or P4")
    number = _required(data.get("number") or f"CS-{uuid4().hex[:12].upper()}", "Case number")
    if db.scalar(select(Case.id).where(Case.number == number)):
        raise ValueError("Case number already exists")
    case = Case(
        number=number, title=_required(data.get("title"), "Title"),
        engineer=_required(data.get("engineer", actor), "Engineer"),
        group_name=_required(data.get("group_name", "Support"), "Group"),
        priority=priority, product=_required(data.get("product", "General"), "Product"),
        source=_required(data.get("source", "Manual"), "Source"), status="Active",
        owner=_owner(data.get("owner", "Support")), created_at=now,
        sla_at=_utc(data["sla_at"]) if data.get("sla_at") else None,
    )
    db.add(case)
    db.flush()
    db.add(Transition(case_id=case.id, from_owner=None, to_owner=case.owner, reason="Case created",
                      actor=actor, at=now, effective_at=now, status=case.status))
    if case.owner == "Support":
        db.add(Segment(case_id=case.id, started_at=now))
    db.flush()
    return case


def add_event(db, case, team, text, analysis: dict, actor, at, source, source_id, observed) -> Event:
    at, observed = _utc(at), _utc(observed)
    if at > observed:
        raise ValueError("Source timestamp cannot be after observation")
    source = _required(source, "Source")
    source_id = str(source_id).strip() if source_id is not None else None
    if source_id:
        existing = db.scalar(select(Event).where(
            Event.case_id == case.id, Event.source == source, Event.source_id == source_id))
        if existing:
            return existing
    if case.status != "Active":
        raise ValueError("Resolved cases cannot receive new updates")
    if not isinstance(analysis, dict):
        raise ValueError("Analysis must be an object")
    event = Event(case_id=case.id, team=_required(team, "Team"), text=_required(text, "Update"),
                  analysis=analysis, actor=_required(actor, "Actor"), at=at, observed_at=observed,
                  source=source, source_id=source_id or None)
    db.add(event)
    db.flush()
    severity = analysis.get("urgency") if analysis.get("action_required") else "Informational"
    if severity not in ("Critical", "High", "Medium", "Informational"):
        severity = "Medium"
    _notify(db, case, f"{case.number}: {team} update — {analysis.get('classification', 'Unclassified')}.",
            severity, observed, f"event:{event.id}")
    db.flush()
    return event


def transition(db, case, owner, reason, actor, now, event_id=None, resolve=False):
    now = _utc(now)
    reason, actor = _required(reason, "Reason"), _required(actor, "Actor")
    owner = case.owner if resolve else _owner(owner)
    if actor != case.engineer:
        raise ValueError("Only the assigned engineer can confirm a transition")
    if case.status != "Active":
        raise ValueError("Resolved cases cannot change ownership")
    previous = db.scalar(select(Transition).where(Transition.case_id == case.id)
                         .order_by(Transition.id.desc()).limit(1))
    if now < (previous.at if previous else case.created_at):
        raise ValueError("Confirmation cannot precede the previous transition")
    effective = now
    if event_id is not None:
        event = db.get(Event, event_id)
        if not event or event.case_id != case.id:
            raise ValueError("Event does not belong to this case")
        if event.observed_at > now:
            raise ValueError("Confirmation cannot precede observation")
        if previous and event.at < previous.effective_at:
            raise ValueError("Source update predates current ownership")
        if db.scalar(select(Transition.id).where(Transition.event_id == event_id)):
            raise ValueError("This update has already been confirmed")
        if not resolve and event.analysis.get("suggested_owner") == owner and (
            event.analysis.get("action_required") or event.analysis.get("classification") == "WAITING"
        ):
            effective = event.at
    unchanged = owner == case.owner and not resolve
    if unchanged and event_id is None:
        raise ValueError("Ownership is unchanged")
    if unchanged:
        # A reviewed update is auditable, but is not a new ownership period.
        effective = previous.effective_at if previous else case.created_at

    should_run = not resolve and owner == "Support"
    if not unchanged:
        active = db.scalar(select(Segment).where(Segment.case_id == case.id, Segment.ended_at.is_(None)))
        if active and not should_run:
            if effective < active.started_at:
                raise ValueError("Source update predates the active clock")
            active.ended_at = effective
        elif not active and should_run:
            db.add(Segment(case_id=case.id, started_at=effective, event_id=event_id))
    old_owner, case.owner = case.owner, owner
    if resolve:
        case.status, case.resolved_at = "Resolved", effective
    change = Transition(case_id=case.id, from_owner=old_owner, to_owner=owner,
                        status=case.status, actor=actor, reason=reason, at=now,
                        effective_at=effective, event_id=event_id)
    db.add(change)
    db.flush()
    message = ("Case resolved." if resolve else f"Reviewed update; ownership remains with {owner}."
               if unchanged else f"Ownership changed from {old_owner} to {owner}.")
    _notify(db, case, f"{case.number}: {message}", "Medium" if should_run and not unchanged else "Informational",
            now, f"transition:{change.id}")
    db.flush()
    return change


def _business(start, end):
    """Weekdays 09:00–17:00 UTC, without a holiday calendar."""
    if end <= start:
        return 0
    def through(point):
        # 0001-01-01 was a Monday. Count complete working weeks without walking history.
        weeks, extra = divmod(point.toordinal()-1,7)
        elapsed = timedelta(hours=(weeks*5+min(extra,5))*8)
        if point.weekday()<5:
            within = point-datetime.combine(point.date(),time(9))
            elapsed += max(timedelta(),min(timedelta(hours=8),within))
        return elapsed
    return int((through(end)-through(start)).total_seconds())


def case_view(db, case, now):
    now = _utc(now)
    segments = _rows(db, Segment, case)
    event = db.scalar(select(Event).where(Event.case_id == case.id)
                      .order_by(Event.at.desc(), Event.id.desc()).limit(1))
    analysis = event.analysis if event else {}
    change = db.scalar(select(Transition).where(Transition.case_id==case.id)
                       .order_by(Transition.id.desc()).limit(1))
    recommendation = analysis.get("recommended_action","Review the case and confirm the next step.")
    age = total = business = 0
    for segment in segments:
        end = min(segment.ended_at or now, now)
        seconds = max(0, int((end - segment.started_at).total_seconds()))
        total += seconds
        if segment.ended_at is None:
            age = seconds
            if analysis.get("classification")=="FYI" and segment.event_id:
                confirmed = db.get(Event,segment.event_id)
                recommendation = confirmed.analysis.get("recommended_action",recommendation)
        business += _business(segment.started_at, end)
    return {
        **_fields(case),
        "servicenow_url": case.servicenow_url if case.servicenow_url and case.servicenow_url.startswith(instance_origin()+"/") else None,
        "age_seconds": age, "cumulative_seconds": total,
        "business_seconds": business,
        "overdue": case.status == "Active" and case.owner == "Support" and age >= 4 * 3600,
        "classification": analysis.get("classification", "Unclassified"),
        "recommended_action": "No further action; case resolved." if case.status=="Resolved" else recommendation,
        "last_update": max(change.at if change else case.created_at,event.at if event else case.created_at),
        "summary": analysis.get("summary", "No updates received."),
    }


def detail_view(db, case, now):
    events = db.scalars(select(Event).where(Event.case_id == case.id)
                        .order_by(Event.at.desc(), Event.id.desc()))
    return {**case_view(db, case, now), "events": [_fields(e) for e in events],
            "segments": [_fields(s) for s in _rows(db, Segment, case)],
            "notifications": [{k:v for k,v in _fields(n).items() if k != "dedupe_key"}
                              for n in _rows(db, Notification, case)],
            "transitions": [_fields(t) for t in _rows(db, Transition, case)]}


def sweep(db, now, preferences):
    now = _utc(now)
    count = 0
    for case in db.scalars(select(Case).where(Case.status == "Active")).all():
        prefs = preferences.get(case.engineer, {})
        if not prefs.get("reminders", True):
            continue
        pending = []
        segment = db.scalar(select(Segment).where(Segment.case_id == case.id, Segment.ended_at.is_(None)))
        threshold = float(prefs.get("threshold_hours", 4))
        if segment and (now - segment.started_at).total_seconds() >= threshold * 3600:
            pending.append((f"followup:{segment.id}", "High",
                            f"{case.number}: engineer action has been pending for at least {threshold:g} hours."))
        if case.sla_at is not None and now >= case.sla_at:
            pending.append((f"sla:{case.sla_at.isoformat()}", "Critical", f"{case.number}: SLA deadline passed."))
        elif case.sla_at is not None and case.sla_at <= now + timedelta(hours=2):
            pending.append((f"approaching:{case.sla_at.isoformat()}", "High",
                            f"{case.number}: SLA deadline is within two hours."))
        for token, severity, message in pending:
            key = f"{case.id}:{token}"
            values = dict(case_id=case.id, dedupe_key=key, engineer=case.engineer, severity=severity,
                          message=message, created_at=now, is_read=False)
            dialect = db.get_bind().dialect.name
            if dialect in ("sqlite", "postgresql"):
                if dialect == "sqlite":
                    from sqlalchemy.dialects.sqlite import insert
                else:
                    from sqlalchemy.dialects.postgresql import insert
                result = db.execute(insert(Notification).values(**values)
                                    .on_conflict_do_nothing(index_elements=["dedupe_key"]))
                count += result.rowcount
            elif not db.scalar(select(Notification.id).where(Notification.dedupe_key == key)):
                db.add(Notification(**values))
                count += 1
    db.flush()
    return count
