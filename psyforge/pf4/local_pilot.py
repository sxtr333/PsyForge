"""K2: exclusive local pilot (delegates to PF4/pilot.py)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from psyforge.pf4.paths import PF4_ROOT, ROOT, RUNS


def pilot_lock_path(run_dir: Path) -> Path:
    return run_dir / "local" / ".pilot_started"


def run_local_pilot(run_dir: Path) -> dict:
    run_dir = run_dir.resolve()
    local = run_dir / "local"
    if local.exists():
        raise FileExistsError(f"LOCAL-v1 уже начат или сохранён: {local}; повтор запрещён")
    # The script itself creates LOCAL exclusively. Reserve at sprint scope
    # outside that directory so the guard doesn't prevent a first launch.
    RUNS.mkdir(parents=True, exist_ok=True)
    if any((p / "local").exists() for p in RUNS.glob("pf4-*")):
        raise FileExistsError("LOCAL-v1 уже выполнен в другом PF4 RUN; повтор запрещён")
    lock = RUNS / ".pf4-local-v1.started"
    try:
        with lock.open("x", encoding="utf-8") as handle:
            handle.write(f"{run_dir}\n")
    except FileExistsError as exc:
        raise FileExistsError(f"LOCAL-v1 уже зарезервирован: {lock}; повтор запрещён") from exc
    py = ROOT / ".venv" / "bin" / "python"
    if not py.is_file():
        py = Path(sys.executable)
    subprocess.run([str(py), "-B", str(PF4_ROOT / "pilot.py"), "--local", str(local)], cwd=ROOT, check=True)
    try:
        subprocess.run(
            [str(py), "-B", str(PF4_ROOT / "pilot_report.py"), str(local)],
            cwd=ROOT,
            check=True,
        )
    except subprocess.CalledProcessError:
        pass
    return json.loads((local / "progress.json").read_text(encoding="utf-8"))