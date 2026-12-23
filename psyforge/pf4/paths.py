from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PF4_ROOT = ROOT / "PF4"
RUNS = ROOT / "runs"


def new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"pf4-{stamp}"


def default_run_dir() -> Path:
    """Prefer explicit RUN from PF_STATE or newest pf4-* with index.json."""
    state = ROOT / "PF_STATE.md"
    if state.is_file():
        for line in state.read_text(encoding="utf-8").splitlines():
            if "runs/pf4-" in line:
                frag = line.split("`")
                for part in frag:
                    if part.startswith("runs/pf4-"):
                        p = ROOT / part.strip()
                        if p.is_dir():
                            return p
    return latest_verified_run() or (RUNS / "pf4-20261213-182300")


def latest_verified_run() -> Path | None:
    candidates = sorted(
        (p for p in RUNS.glob("pf4-*") if (p / "index.json").is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for p in candidates:
        try:
            doc = json.loads((p / "index.json").read_text(encoding="utf-8"))
            if (isinstance(doc, dict) and doc.get("schema") == "pf4-index-v1"
                    and doc.get("status") in ("DONE", "PARTIAL", "REF_PASS", "LOCAL_PARTIAL", "LOCAL_PASS")
                    and isinstance(doc.get("experiments"), list) and doc["experiments"]):
                return p
        except (OSError, ValueError):
            continue
    return None