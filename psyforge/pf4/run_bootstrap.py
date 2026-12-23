"""K0: RUN contract, roster, state."""
from __future__ import annotations

import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from psyforge.pf4.paths import PF4_ROOT, ROOT


def _git_status() -> str:
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return proc.stdout.strip() or "(clean)"
    except (OSError, subprocess.TimeoutExpired):
        return "(unknown)"


def _sha256sums_ok() -> bool:
    sums = PF4_ROOT / "SHA256SUMS"
    if not sums.is_file():
        return False
    proc = subprocess.run(
        ["sha256sum", "-c", str(sums)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def bootstrap_run(run_dir: Path) -> dict[str, Any]:
    run_dir = run_dir.resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "checkpoints").mkdir(exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    contract = {
        "schema": "pf4-contract-v1",
        "run_id": run_dir.name,
        "created_utc": now,
        "pf4_package": str(PF4_ROOT.relative_to(ROOT)),
        "sha256sums_ok": _sha256sums_ok(),
        "python": platform.python_version(),
        "git_status": _git_status(),
    }
    roster = {
        "schema": "pf4-roster-v1",
        "agents": [
            {
                "role": "coordinator",
                "id": "main-chat",
                "started_utc": now,
                "paths": ["psyforge/app.py", "psyforge/pf4/", "start-psyforge.sh"],
            },
            {
                "role": "pf4-case",
                "id": "c8fc3e57-30a3-4554-8edf-ec4b20632dd4",
                "started_utc": now,
                "status": "background",
            },
            {
                "role": "pf4-trials",
                "id": "bc930c0f-4559-4f1e-ba91-fb84be03bfc4",
                "started_utc": now,
                "status": "background",
            },
            {
                "role": "pf4-room",
                "id": "eaf25820-e446-4cf0-8f15-9e9b1263477b",
                "started_utc": now,
                "status": "background",
            },
            {
                "role": "pf4-analysis",
                "id": "a1d42ba4-6a2a-4ca6-afda-f5be51c58ef6",
                "started_utc": now,
                "status": "background",
            },
        ],
    }
    state = {"schema": "pf4-state-v1", "phase": "K0", "updated_utc": now}
    _atomic_write(run_dir / "contract.json", contract)
    _atomic_write(run_dir / "roster.json", roster)
    _atomic_write(run_dir / "state.json", state)
    return contract


def _atomic_write(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)