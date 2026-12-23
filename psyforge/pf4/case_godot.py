"""Resolve scene path for Godot case viewer."""
from __future__ import annotations

import json
from pathlib import Path


def default_scene_for_index(index_path: Path) -> Path | None:
    index_path = index_path.resolve()
    run_dir = index_path.parent
    idx = json.loads(index_path.read_text(encoding="utf-8"))
    for exp in idx.get("experiments", []):
        if exp.get("id") == "LOCAL-v1" and exp.get("origin") == "ollama":
            report = run_dir / "local" / "report"
            for seed in exp.get("seeds") or [47001]:
                scene = report / f"scene-{seed}.json"
                if scene.is_file():
                    return scene
    ref = run_dir / "reference"
    for seed in (200000, 200001, 200002):
        scene = ref / f"scene-{seed}.json"
        if scene.is_file():
            return scene
    packaged = Path(__file__).resolve().parents[2] / "PF4" / "demo" / "scene-200000.json"
    return packaged if packaged.is_file() else None