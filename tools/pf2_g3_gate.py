#!/usr/bin/env python3
"""G3 gate: local objects run must have accepted non-noop spatial ops."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    run = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs" / "local-objects-latest"
    sp = run / "spatial.json"
    if not sp.is_file():
        print("G3 FAIL missing", sp, file=sys.stderr)
        return 3
    doc = json.loads(sp.read_text(encoding="utf-8"))
    hits = []
    for label, stream in doc.get("branches", {}).items():
        for frame in stream:
            act = frame.get("action") or {}
            res = frame.get("result") or {}
            if act.get("op") not in (None, "noop") and res.get("accepted"):
                hits.append(f"{label}:t{frame.get('tick')}:{act.get('op')}")
    if not hits:
        print("G3 FAIL no accepted spatial ops in", run, file=sys.stderr)
        return 4
    print("G3 OK", run.name, hits)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())