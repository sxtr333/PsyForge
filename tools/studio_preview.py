"""Reconstruct one complete training recording from a read-only job checkpoint for QA."""
import argparse
import json
from contextlib import closing
from pathlib import Path
import sqlite3

from psyforge.studio import studies, actors, mind, replay


def preview(job, index):
    task=json.loads(job.read_bytes())
    p=task["params"]
    if task["sources"]!=studies.sources(True) or not task["series"]:
        raise ValueError("Нужна серия той же версии")
    if not 0<=index<min(task["done"],p["repeats"]):
        raise ValueError("Этот старт подбора ещё не завершён")
    uri=job.with_suffix(".sqlite").resolve().as_uri()+"?mode=ro"
    actor=actors.Interview(":memory:",task["model"],task["digest"])
    actor.close()
    with closing(sqlite3.connect(uri)) as db:
        actor.db=replay.Lookup(db)
        actor.ready=True
        record=mind.matched_lives(actor,p["seed"]+index,p["count"],p["variant"],
                                  baseline=p["baseline"],followup=p["followup"],cadence=p["cadence"])
    studies.verify_run(record)
    record.update(id="preview-"+task["id"]+"-"+str(index),date=task["created"],preview=True,
                  partition="training",job=task["id"],sources=task["sources"])
    return record


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("job",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--index",type=int,default=0)
    args=parser.parse_args()
    record=preview(args.job,args.index)
    path=args.output/(record["id"]+".json")
    with path.open("xb") as f:
        f.write(studies.raw(record))
    print(path,studies.digest(path.read_bytes()))
