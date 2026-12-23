"""Offline mock batch utilities (quiet v1 today; objects via lab synthesizers)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pfkit.contracts import Pair

from psyforge.config import build_config
from psyforge.lab.quiet import summarize_with_swap_check


async def run_mock_quiet_series(
    seeds: tuple[int, ...],
    out: Path,
    *,
    dir_prefix: str = "quiet",
) -> tuple[tuple[Pair, ...], dict[str, Any]]:
    """Run mock pairs into out/{prefix}-{seed}; does not invoke local/cloud backends."""
    from psyforge.app import run_to_directory

    out.mkdir(parents=True, exist_ok=True)
    pairs: list[Pair] = []
    for seed in seeds:
        run_dir = out / f"{dir_prefix}-{seed}"
        config = build_config("mock")
        pair = await run_to_directory(config, seed, run_dir, probe_local=False)
        pairs.append(pair)
    summary = summarize_with_swap_check(tuple(pairs))
    write_series_summary(out, summary, label=f"mock-{dir_prefix}")
    return tuple(pairs), summary


def write_series_summary(base: Path, summary: dict[str, Any], *, label: str) -> Path:
    payload = {"label": label, **summary}
    path = base / "summary.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def episode_ids_from_seeds(seeds: tuple[int, ...], *, prefix: str) -> tuple[str, ...]:
    return tuple(f"{prefix}-{s}" for s in seeds)