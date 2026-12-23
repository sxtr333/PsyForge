"""PF6 output paths and scene constants (read-only)."""

from __future__ import annotations

import json
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
KIT = (_PROJECT_ROOT / "PF6").resolve()
DEFAULT_OUT = (_PROJECT_ROOT / "runs" / "pf6-first").resolve()

# Same coordinates as PF6/pilot.py — used by Godot for figure placement.
PLACES: dict[str, list[float]] = {
    "слева": [-1.6, -0.6],
    "справа": [1.6, -0.6],
    "дальше": [0, -2.1],
    "ближе": [0, -0.8],
}

MEETING_WAVES = (1, 2, 3)
ARMS = ("S", "D", "K")
BASELINE_ARM = "T0"


def resolve_out(out: str | Path | None = None) -> Path:
    """Resolve OUT directory. Default ``runs/pf6-first`` must stay inside the repo."""
    explicit = out is not None
    root = out if explicit else DEFAULT_OUT
    path = Path(root).expanduser()
    if not path.is_absolute():
        path = (_PROJECT_ROOT / path).resolve()
    else:
        path = path.resolve()
    if path.is_symlink() or (path.exists() and path.parent.is_symlink()):
        raise ValueError("refusing symlink OUT")
    if not explicit and not path.is_relative_to(_PROJECT_ROOT):
        raise ValueError("OUT must stay inside project")
    return path


def study_dir(out: str | Path | None = None) -> Path:
    return resolve_out(out) / "study"


def protocol() -> dict:
    data = json.loads((KIT / "protocol.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("invalid protocol.json")
    return data


def topic_for_wave(wave: int) -> str | None:
    if wave not in MEETING_WAVES:
        return None
    topics = protocol()["topics"]
    return topics[wave - 1]