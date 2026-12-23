"""PF3 C2: objects-study-v1 mock series (20+20)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from psyforge.config import build_config
from psyforge.lab.objects import summarize_objects
from psyforge.study.objects_run import pair_from_run_directory

OBJECTS_STUDY_DEV: tuple[int, ...] = tuple(range(41000, 41020))
OBJECTS_STUDY_HOLDOUT: tuple[int, ...] = tuple(range(61000, 61020))


def validate_study_seeds() -> None:
    dev = set(OBJECTS_STUDY_DEV)
    hold = set(OBJECTS_STUDY_HOLDOUT)
    if dev & hold:
        raise ValueError("dev/holdout overlap")


def default_plan() -> dict[str, Any]:
    validate_study_seeds()
    from psyforge.lab.protocol import default_hypothesis

    hypo = default_hypothesis(scenario="objects-study-v1")
    hypo["dev_seeds"] = list(OBJECTS_STUDY_DEV)
    hypo["holdout_seeds"] = list(OBJECTS_STUDY_HOLDOUT)
    hypo["scenario_version"] = "objects-study-v1"
    return hypo


def episode_view_command(run_dir: Path) -> str:
    return f"python -m psyforge replay {run_dir} --viewer white --view"


async def _run_seed(seed: int, out: Path) -> Path:
    from psyforge.app import run_to_directory

    run_dir = out / f"objects-study-{seed}"
    config = build_config("mock")
    await run_to_directory(
        config,
        seed,
        run_dir,
        probe_local=False,
        scenario="objects-study",
    )
    return run_dir


async def run_series(
    seeds: tuple[int, ...],
    out: Path,
    *,
    label: str,
) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    pairs = []
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        run_dir = await _run_seed(seed, out)
        pair, _ = pair_from_run_directory(run_dir)
        pairs.append(pair)
        rows.append(
            {
                "seed": seed,
                "episode_id": pair.case.episode_id,
                "path": str(run_dir),
                "view": episode_view_command(run_dir),
            }
        )
    summary = summarize_objects(tuple(pairs))
    payload = {"label": label, "seeds": list(seeds), "summary": summary, "runs": rows}
    (out / f"summary-{label}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    pairs_path = out / "pairs.jsonl"
    with pairs_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return payload


async def run_full_study(out: Path, plan_path: Path | None = None) -> dict[str, Any]:
    plan = default_plan()
    if plan_path and plan_path.is_file():
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    dev = await run_series(tuple(plan.get("dev_seeds", OBJECTS_STUDY_DEV)), out / "dev", label="dev")
    hold = await run_series(
        tuple(plan.get("holdout_seeds", OBJECTS_STUDY_HOLDOUT)),
        out / "holdout",
        label="holdout",
    )
    combined = {
        "dev": dev["summary"],
        "holdout": hold["summary"],
        "dev_delta_pp": dev["summary"].get("delta_pp"),
        "holdout_delta_pp": hold["summary"].get("delta_pp"),
    }
    (out / "summary.json").write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return combined