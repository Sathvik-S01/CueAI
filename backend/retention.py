"""Dry-run first. Site owners must choose an approved retention period."""

import argparse
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .core import Case, Event, Notification, Segment, Transition
from .storage import ImportBatch, engine_for, now


def expire(db, cutoff, apply=False):
    ids = list(db.scalars(select(Case.id).where(Case.status=="Resolved", Case.resolved_at<cutoff)))
    batches = list(db.scalars(select(ImportBatch.id).where(ImportBatch.approved,ImportBatch.completed<cutoff)))
    if apply:
        for model in (Notification,Segment,Transition,Event):
            db.execute(delete(model).where(model.case_id.in_(ids)))
        db.execute(delete(Case).where(Case.id.in_(ids)))
        db.execute(delete(ImportBatch).where(ImportBatch.id.in_(batches)))
    return {"resolved_cases":len(ids),"reviewed_batches":len(batches),"applied":apply}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days",type=int,required=True)
    parser.add_argument("--apply",action="store_true",help="Delete eligible records and related audit history.")
    args = parser.parse_args()
    if args.days<1:
        parser.error("Use a positive retention period.")
    with Session(engine_for("operations.sqlite")) as db, db.begin():
        print(expire(db,now()-timedelta(days=args.days),args.apply))
