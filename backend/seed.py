"""Reproducible, entirely synthetic follow-up scenarios for the demo database."""

from datetime import timedelta

from sqlalchemy import select, update as sql_update

from .analysis import classify
from .core import Case, Notification, add_event, create_case, transition


SCENARIOS = [
    ("Repository search returns stale results", "Engineering", "Please validate the refreshed search index."),
    ("Archive connector misses nightly jobs", "GTS", "The integration team is still investigating the scheduler."),
    ("Document preview shows blank pages", "Customer", "The new sample renders correctly after the update."),
    ("Folder permissions lag after migration", "DBA", "A proposed fix is ready for validation on the migrated folder."),
    ("Metadata mapping drops custom fields", "PS", "FYI: the mapping assessment is scheduled for Thursday."),
    ("Bulk export stops before completion", "Engineering", "Which export batch first showed the warning?"),
    ("Workspace provisioning stalls", "SAP", "Dependency cleared; workspace provisioning can resume."),
    ("Identity sync skips nested groups", "Customer", "The nested group now appears in the directory."),
    ("Template preview uses old branding", "GTS", "A proposed fix is available for the preview cache."),
    ("Retention policy fails validation", "Engineering", "The policy compiler investigation is in progress."),
    ("Workspace links open a blank tab", "Customer", "FYI: the capture instructions were sent; the requested browser comparison is outstanding."),
    ("Signing workflow repeats a step", "PS", "Please verify the updated workflow definition."),
    ("Index queue grows after restart", "DBA", "The database dependency resolved; indexing can resume."),
    ("Search facets show inconsistent counts", "Engineering", "The team is still working on facet reconciliation."),
    ("Document numbering skips a sequence", "Customer", "The regenerated document now has the expected number."),
    ("Authentication prompts after refresh", "GTS", "Please validate the revised session lifetime."),
    ("Archive restore pauses at verification", "Incident Management", "FYI: restore monitoring remains in place."),
    ("Records export omits audit fields", "Engineering", "Can you confirm the fields on the latest export?"),
    ("Provisioning sync duplicates a role", "SAP", "Blocker removed; the role reconciliation can be retried."),
    ("PDF assembly reorders attachments", "PS", "The assembly team is still investigating the ordering."),
    ("Document merge strips a footer", "Customer", "The corrected template preserved the footer."),
    ("Link resolver loses the workspace path", "GTS", "A workaround is ready for validation on linked workspaces."),
    ("Database cleanup exceeds its window", "DBA", "The cleanup assessment is in progress."),
    ("Permission report excludes inherited grants", "Engineering", "Which inherited grant is absent from the report?"),
]


def seed(db, now):
    products = ("Content Server", "Extended ECM", "OTDS", "PowerDocs")
    for i, (title, team, update) in enumerate(SCENARIOS):
        number = f"CS-{10421 + i}"
        if db.scalar(select(Case.id).where(Case.number == number)):
            continue
        engineer = "river" if i % 4 == 3 else "demo"
        group = "Platform Services" if engineer == "river" else "Cloud Support"
        opened = now - timedelta(hours=80 + 3*i)
        priority = ("P1", "P2", "P3", "P4", "P2")[i % 5]
        case = create_case(db, dict(
            number=number, title=title, product=products[i % 4], priority=priority,
            owner="Support", engineer=engineer, group_name=group, source="Synthetic demo",
            sla_at=now + timedelta(hours=(-3, 1, 28, 41, -9, 64)[i % 6]),
        ), engineer, opened)
        handoff = f"Please investigate with {team}: {title.lower()}."
        handoff_at = opened + timedelta(hours=1 + i % 4)
        first = add_event(db, case, "Support", handoff,
                          classify(handoff, "Support", "Support", priority), engineer,
                          handoff_at, "Synthetic demo", number + "-01", handoff_at)
        transition(db, case, team, "Requested partner investigation.", engineer,
                   handoff_at + timedelta(minutes=3), first.id)
        at = now - timedelta(hours=(12, 7, 18, 3, 26, 1, 21, 8)[i % 8], minutes=i)
        author = "Support" if i == 10 else team
        analysis = classify(update, author, case.owner, priority)
        second = add_event(db, case, author, update, analysis, engineer, at,
                           "Synthetic demo", number + "-02", at + timedelta(minutes=1))
        if analysis["action_required"]:
            transition(db, case, "Support", "Confirmed follow-up after the partner update.", engineer,
                       at + timedelta(minutes=4), second.id)
        if i in (2, 8, 14, 20):
            final = at + timedelta(minutes=28)
            note = "FYI: validation succeeded; the case can be closed."
            event = add_event(db, case, "Support", note, classify(note, "Support", case.owner, priority),
                              engineer, final, "Synthetic demo", number + "-03", final)
            transition(db, case, case.owner, "Confirmed successful validation.", engineer,
                       final + timedelta(minutes=1), event.id, resolve=True)
    db.execute(sql_update(Notification).where(Notification.created_at < now - timedelta(hours=12)).values(is_read=True))
