"""Offline compare manifest for Godot (family + objects gallery)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from psyforge.family.sim import episode

ROOT = Path(__file__).resolve().parents[2]


OBJECTS_GALLERY = (
    ("local-objects-23", "runs/local-objects-23", "local"),
    ("gate-objects-mock", "runs/gate-objects-mock", "mock"),
)


FAMILY_EPISODES = (
    ("family-302", 302, True),
    ("family-45-counter", 45, True),
    ("family-42", 42, True),
    ("family-302-nomem", 302, False),
)


def write_bundle(out: Path, *, objects_runs: tuple[tuple[str, str, str], ...] | None = None) -> Path:
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    objects = objects_runs or OBJECTS_GALLERY
    entries: list[dict[str, Any]] = []
    for eid, seed, mem in FAMILY_EPISODES:
        ep = episode(seed, memory=mem)
        ep["id"] = eid
        ep["kind"] = "family"
        ep["profile"] = "mock"
        entries.append(ep)
    obj_refs = []
    for oid, rel, profile in objects:
        p = (ROOT / rel).resolve()
        obj_refs.append(
            {
                "id": oid,
                "kind": "objects",
                "profile": profile,
                "replay_path": str(p),
                "session": str(p / "session.json") if (p / "session.json").is_file() else None,
                "spatial": str(p / "spatial.json") if (p / "spatial.json").is_file() else None,
            }
        )
    bundle = {
        "schema": "pf3-compare-v1",
        "default_entry": "family-302",
        "family": entries,
        "objects": obj_refs,
    }
    path = out / "compare.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "compare": str(path),
                "reproduce": "./start-psyforge.sh compare",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def latest_bundle_dir() -> Path:
    runs = ROOT / "runs"
    tagged = runs / "pf3-20261213-arch"
    if tagged.is_dir():
        return tagged
    candidates = sorted(
        (p for p in runs.glob("pf3-*") if p.is_dir()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else runs / "pf3-20261213-arch"