"""Read/update .pf2-local generation counter (coordinator budget)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

LOCAL_CAP = 96


def progress_path(root: Path | None = None) -> Path:
    base = root or Path(__file__).resolve().parents[2]
    return base / ".pf2-local" / "progress.json"


def read_local_requests(path: Path | None = None) -> int:
    p = path or progress_path()
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 16_384:
        return 0
    data = json.loads(p.read_text(encoding="utf-8"))
    raw = data.get("local_requests", 0)
    return int(raw) if isinstance(raw, int) and raw >= 0 else 0


def add_local_requests(delta: int, *, cap: int = LOCAL_CAP, path: Path | None = None) -> int:
    if delta <= 0:
        return read_local_requests(path)
    p = path or progress_path()
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    current = read_local_requests(p) if p.is_file() else 0
    new_total = min(current + delta, cap)
    payload: dict
    if p.is_file() and not p.is_symlink():
        payload = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            payload = {}
    else:
        payload = {"status": "WORKING", "local_requests": 0}
    payload["local_requests"] = new_total
    fd, tmp_name = tempfile.mkstemp(prefix="progress-", dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        Path(tmp_name).replace(p)
    finally:
        if Path(tmp_name).exists():
            Path(tmp_name).unlink(missing_ok=True)
    return new_total


__all__ = ["LOCAL_CAP", "add_local_requests", "progress_path", "read_local_requests"]