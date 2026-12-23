"""Generate and validate the three study partitions, or inspect a saved database."""
import argparse
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from psyforge.studio import studies, replay
from psyforge.studio.__main__ import ARCHIVE

STANDARD = dict(seed=12000,repeats=50,count=100,baseline=10,followup=10,cadence=3,
                variant=0,endpoint="demands",window="после",order="auto")


def benchmark(folder=None, params=None):
    if folder is None:
        with tempfile.TemporaryDirectory() as temp:
            return benchmark(Path(temp),params)
    report=studies.create(folder,params or STANDARD)
    with closing(studies.open_study(folder,report["id"])) as db:
        return dict(**report,checks=studies.integrity(db))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    opts=parser.add_mutually_exclusive_group()
    opts.add_argument("--save",action="store_true",help="Save an additional series in the studio archive")
    opts.add_argument("--verify",type=Path,help="Verify an existing SQLite experiment")
    opts.add_argument("--replay",type=Path,help="Recompute from the manifest and compare every recording")
    args=parser.parse_args()
    path=args.verify or args.replay
    if path:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            report=studies.manifest(db)
            result=studies.integrity(db)
            if args.replay and report.get("model"):
                result.update(replay.reproduce(db))
        if args.replay and not report.get("model"):
            with tempfile.TemporaryDirectory() as work:
                reproduced=studies.create(Path(work),report["params"],replay_version=report["version"],replay_manifest=report)
            if report.get("discovery")!=reproduced.get("discovery"):
                raise SystemExit("Повторная фиксация гипотезы отличается от архива")
            if reproduced["fingerprint"]!=report["fingerprint"]:
                raise SystemExit("Повторный расчёт отличается от архива")
            result["reproduced"]=True
    else:
        result=benchmark(ARCHIVE/"series" if args.save else None)
    print(json.dumps(result,ensure_ascii=False,indent=2))
