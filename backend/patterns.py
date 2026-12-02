"""Generate a synthetic training fixture from the ordered categories of a reviewed batch."""

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from random import Random

from sqlalchemy.orm import Session

from .acquisition import PRODUCTS
from .storage import ImportBatch, engine_for


def synthesize(records,seed):
    rng = Random(seed)
    sequences = defaultdict(list)
    for row in records:
        sequences[row["number"]].append(row)
    result = []
    for i, sequence in enumerate(sequences.values(),1):
        time = datetime(2024,1,1,tzinfo=timezone.utc) + timedelta(days=rng.randrange(120))
        product,priority = rng.choice(PRODUCTS[:4]),rng.choice(("P1","P2","P3","P4"))
        for row in sorted(sequence,key=lambda r:r["timestamp"] or "9999"):
            time += timedelta(minutes=rng.randrange(5,480))
            result.append(dict(case_number=f"TRAINING-{i:04d}",product=product,priority=priority,owner=row["owner"],
                               classification=row["classification"],team=row["team"],timestamp=time.isoformat()))
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=int)
    parser.add_argument("output",type=Path,help="New CSV path; existing files are never overwritten.")
    parser.add_argument("--seed",type=int,default=42)
    args = parser.parse_args()
    with Session(engine_for("operations.sqlite")) as db:
        batch = db.get(ImportBatch,args.batch)
        if not batch or not batch.approved:
            parser.error("Select an approved batch.")
        rows = synthesize(json.loads(batch.records),args.seed)
    with args.output.open("x",encoding="utf-8",newline="") as file:
        writer = csv.DictWriter(file,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Generated {len(rows)} synthetic updates. Keep within the approved evaluation boundary.")
