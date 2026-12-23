"""RUN/index.json v1 builder."""
from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from psyforge.pf4.paths import PF4_ROOT


def _rel(run: Path, p: Path) -> str:
    return str(p.resolve().relative_to(run.resolve()))


def build_index(run_dir: Path) -> dict[str, Any]:
    run_dir = run_dir.resolve()
    experiments: list[dict[str, Any]] = []
    warnings: list[str] = []

    ref = run_dir / "reference"
    if ref.is_dir() and (ref / "summary.json").is_file():
        summary = json.loads((ref / "summary.json").read_text(encoding="utf-8"))
        experiments.append(
            {
                "id": "REF-v1",
                "origin": "reference",
                "protocol_version": "REF-v1",
                "plan_sha256": None,
                "model_digest": None,
                "seeds": summary.get("example_seeds", []),
                "metrics": summary,
                "artifacts": {
                    "lab_html": _rel(run_dir, ref / "PsyForge_Lab.html"),
                    "pairs_csv": _rel(run_dir, ref / "pairs.csv"),
                },
            }
        )

    local = run_dir / "local"
    if local.is_dir() and (local / "plan.json").is_file():
        plan = json.loads((local / "plan.json").read_text(encoding="utf-8"))
        prog = {}
        if (local / "progress.json").is_file():
            prog = json.loads((local / "progress.json").read_text(encoding="utf-8"))
        model = None
        if (local / "model.json").is_file():
            model = json.loads((local / "model.json").read_text(encoding="utf-8"))
        experiments.append(
            {
                "id": "LOCAL-v1",
                "origin": "ollama",
                "protocol_version": plan.get("version", "local-pilot-v1"),
                "plan_sha256": plan.get("script_sha"),
                "model_digest": (model or {}).get("digest"),
                "seeds": plan.get("seeds", []),
                "attempted": prog.get("attempted"),
                "valid": prog.get("valid"),
                "metrics": _load_json_safe(local / "results.json"),
                "artifacts": {
                    "turns": _rel(run_dir, local / "turns.jsonl") if (local / "turns.jsonl").is_file() else None,
                    "report": _rel(run_dir, local / "report") if (local / "report").is_dir() else None,
                },
            }
        )

    # Bundled REF fallback from package
    if not any(exp["origin"] == "reference" for exp in experiments):
        warnings.append("REF display uses the packaged calibration")
        experiments.append(
            {
                "id": "REF-packaged",
                "origin": "reference",
                "protocol_version": "REF-v1",
                "artifacts": {},
            }
        )

    status = "PARTIAL"
    if local.is_dir():
        prog_path = local / "progress.json"
        if prog_path.is_file():
            st = json.loads(prog_path.read_text(encoding="utf-8")).get("state")
            if st == "COMPLETE":
                status = "LOCAL_PASS"
            elif st == "PARTIAL":
                status = "LOCAL_PARTIAL"
    if ref.is_dir() and not local.is_dir():
        status = "REF_PASS"

    inputs = {
        f"PF4/{name}": PF4_ROOT / name
        for name in ("engine.py", "pilot.py", "render.py", "case/avatar.json", "case/entry.json",
                     "research/observed.json", "demo/summary.json")
    }
    inputs["PF4/demo/plan.json"] = PF4_ROOT / "demo/plan.json"
    inputs.update({
        f"RUN/{name}": run_dir / name
        for name in ("reference/plan.json", "reference/summary.json", "reference/selection.json", "reference/pairs.csv",
                     "local/plan.json", "local/model.json", "local/turns.jsonl",
                     "local/progress.json", "local/results.json")
    })
    doc = {
        "schema": "pf4-index-v1",
        "run_id": run_dir.name,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_hashes": {key: hashlib.sha256(path.read_bytes()).hexdigest()
                          for key, path in inputs.items() if path.is_file()},
        "experiments": experiments,
        "warnings": warnings,
        "status": status,
        "subject": json.loads((PF4_ROOT / "case/entry.json").read_text(encoding="utf-8")),
        "avatar": json.loads((PF4_ROOT / "case/avatar.json").read_text(encoding="utf-8")),
        "observed_p01": json.loads((PF4_ROOT / "research/observed.json").read_text(encoding="utf-8")),
        "default_experiment": "LOCAL-v1" if local.is_dir() else "REF-v1",
        "ui": {
            "ref_lab": _rel(run_dir, ref / "PsyForge_Lab.html") if ref.is_dir() else None,
            "blind": "blind.html" if (run_dir / "blind.html").is_file() else None,
        },
    }
    from psyforge.pf4.lab_data import project_index
    from psyforge.pf4.lab_launch import _local_records, _ref_records

    projected = project_index(doc, run_dir)
    doc["warnings"] = projected["warnings"]
    for exp in projected["experiments"]:
        origin = exp["origin"]
        if origin == "reference":
            _ref_records(exp, run_dir)
            plan_key = "PF4/demo/plan.json" if exp["id"] == "REF-packaged" else "RUN/reference/plan.json"
            exp["plan_sha256"] = doc["source_hashes"].get(plan_key)
            exp.update(attempted=(exp.get("metrics") or {}).get("eval_n"), coverage=1.0,
                       valid=(exp.get("metrics") or {}).get("eval_n"), failed=0)
        elif origin == "ollama":
            _local_records(exp)
            plan_path = local / "plan.json"
            exp["plan_sha256"] = hashlib.sha256(plan_path.read_bytes()).hexdigest()
            exp["coverage"] = exp["complete_triplets"] / 4
        exp["conditions"] = exp.get("condition_labels", {})
        exp["event_count"] = len({(e["seed"], e["step"]) for e in exp["episodes"]})
    doc["experiments"] = projected["experiments"]
    _atomic_write(run_dir / "index.json", doc)
    return doc


def _load_json_safe(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _atomic_write(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)