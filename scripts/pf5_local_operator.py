#!/usr/bin/env python3
"""Explicit PF5 experiment command; primary Godot startup never calls it."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from psyforge.pf5 import evidence

OUT = ROOT / "runs" / "pf5-s01"


def still_in_work() -> bool:
    record = json.loads((OUT / "clock.json").read_text(encoding="utf-8"))
    left = record["end"] - time.time()
    return (960 < left <= 9000 and not (OUT / "STOP").is_file() and not (OUT / "FINISHED").is_file())


def main() -> int:
    if sys.argv[1:] != ["--run"]:
        print("Usage: .venv/bin/python -B scripts/pf5_local_operator.py --run", file=sys.stderr)
        return 2
    print("PF5 prior:", evidence.audit_prior(), flush=True)
    if not still_in_work():
        print("No new generation: outside the active operator window.", file=sys.stderr)
        return 2
    result = evidence.run_local(active=still_in_work)
    print(json.dumps({key: value for key, value in result.items() if key != "pairs"},
                     ensure_ascii=False, indent=2), flush=True)
    return 0 if result.get("status") == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
