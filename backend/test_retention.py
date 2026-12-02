from datetime import datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .core import Base, Case, Event, add_event, create_case, transition
from .retention import expire
from .storage import Settings


def test_retention_requires_apply_and_preserves_active_cases():
    clock = datetime(2025,2,1)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Settings.metadata.create_all(engine)
    with Session(engine) as db:
        cases = [create_case(db,{"number":n,"title":"Training","priority":"P3"},"pilot",clock)
                 for n in ("TRAINING-1","TRAINING-2")]
        for case in cases:
            add_event(db,case,"Support","FYI",{"classification":"FYI"},"pilot",clock,"synthetic",case.number,clock)
        transition(db,cases[0],"Support","Training concluded","pilot",clock,resolve=True)
        db.commit()
        cutoff = clock+timedelta(days=1)
        assert expire(db,cutoff)["resolved_cases"]==1
        assert len(db.scalars(select(Case)).all())==2
        expire(db,cutoff,True)
        db.commit()
        assert [c.number for c in db.scalars(select(Case))]==["TRAINING-2"]
        assert [e.source_id for e in db.scalars(select(Event))]==["TRAINING-2"]
