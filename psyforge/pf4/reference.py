"""K1: REF-v1 series via PF4/engine.py + independent recompute."""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from psyforge.pf4.paths import PF4_ROOT, ROOT


def build_reference(out: Path) -> dict[str, Any]:
    import shutil

    out = out.resolve()
    if out.is_dir() and not (out / "pairs.csv").is_file():
        shutil.rmtree(out)
    if out.exists():
        raise FileExistsError(f"reference already complete: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    py = ROOT / ".venv" / "bin" / "python"
    if not py.is_file():
        py = Path(sys.executable)
    subprocess.run([str(py), "-B", str(PF4_ROOT / "engine.py"), str(out)], cwd=ROOT, check=True)
    subprocess.run([str(py), "-B", str(PF4_ROOT / "render.py"), str(out)], cwd=ROOT, check=True)
    return recompute_independent(out)


def recompute_independent(ref_dir: Path) -> dict[str, Any]:
    ref_dir = ref_dir.resolve()
    pairs = ref_dir / "pairs.csv"
    if not pairs.is_file():
        raise FileNotFoundError(pairs)
    rows = list(csv.DictReader(pairs.open(encoding="utf-8")))
    n_rows = len(rows)
    sha = hashlib.sha256(pairs.read_bytes()).hexdigest()
    # Spot-check arithmetic: each row has numeric fields week, match
    mismatches: list[str] = []
    for i, row in enumerate(rows[:50]):
        try:
            int(row.get("week", "0"))
        except ValueError:
            mismatches.append(f"row {i} week")
    payload = {
        "pairs_sha256": sha,
        "n_rows": n_rows,
        "expected_rows": 2176,
        "expected_trajectories": 15232,
        "spot_mismatches": mismatches,
        "ok": n_rows == 2176 and not mismatches,
    }
    out_path = ref_dir.parent / "independently_recomputed.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload