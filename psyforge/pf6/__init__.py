"""
PF6 — read-only study loader, compare, Godot bridge hooks.

``load_bundle(out=None)`` — catalog for archive/player (see ``catalog.load_bundle``).
``build_compare(seed, left_arm, right_arm, out)`` — dual-arm timeline (``compare.build_compare``).
``meeting_events`` / ``snapshot_at`` — thin helpers for the player bridge.
Does not call Ollama or mutate study data.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from psyforge.pf6.archive import (
    RunArchive,
    detect_spatial_meeting,
    digest,
    event_address,
    load_run,
    list_meetings,
    meeting_status,
    snapshot_at as _snapshot_at,
    verify_chain,
)
from psyforge.pf6.catalog import load_bundle, pick_default_meeting
from psyforge.pf6.compare import build_compare
from psyforge.pf6.paths import DEFAULT_OUT, KIT, PLACES, resolve_out, study_dir

__all__ = [
    "DEFAULT_OUT",
    "KIT",
    "PLACES",
    "RunArchive",
    "build_compare",
    "detect_spatial_meeting",
    "digest",
    "event_address",
    "load_bundle",
    "load_run",
    "list_meetings",
    "meeting_events",
    "meeting_status",
    "pick_default_meeting",
    "resolve_out",
    "snapshot_at",
    "study_dir",
    "verify_chain",
]


def meeting_events(seed: int, arm: str, out: str | Path | None = None) -> list[dict[str, Any]]:
    arch = load_run(out)
    rec = arch.by_key().get((seed, arm))
    if rec is None:
        return []
    return list(rec.get("events", []))


def snapshot_at(
    seed: int,
    arm: str,
    t_ms: int,
    out: str | Path | None = None,
) -> dict[str, Any]:
    arch = load_run(out)
    rec = arch.by_key().get((seed, arm))
    if rec is None:
        return {"figures": {}, "actors": [], "line": None}
    return _snapshot_at(rec, t_ms)