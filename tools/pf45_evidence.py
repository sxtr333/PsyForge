#!/usr/bin/env python3
"""Reproduce offline PF45 evidence without querying the model or changing its journal."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
from statistics import fmean, stdev
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PF4 import pilot


def rejection_counts(run: Path) -> dict:
    rows = [json.loads(line) for line in (run / "local/turns.jsonl").read_text(encoding="utf-8").splitlines()]
    reasons: Counter[str] = Counter()
    valid: Counter[str] = Counter()
    for row in rows:
        if "error" not in row:
            valid[row["arm"]] += 1
            continue
        # Inspect only the saved body against the unchanged validator. The
        # historical service envelope was not retained, so don't infer it.
        raw = row.get("raw")
        try:
            pilot.validate({"done": True, "model": pilot.MODEL, "message": {"content": raw}}, row["week"] - 1)
        except (ValueError, KeyError, TypeError) as exc:
            reasons[str(exc)] += 1
        else:
            reasons["body does not explain rejection; service envelope unavailable"] += 1
    return {"logged_calls": len(rows), "valid_by_arm": {arm: valid[arm] for arm in pilot.ARMS},
            "rejected_by_reproduced_body_reason": dict(reasons)}


def reference_counts(run: Path) -> dict:
    ref = run / "reference"
    summary = json.loads((ref / "summary.json").read_text(encoding="utf-8"))
    a, b = summary["a"], summary["b"]
    with (ref / "pairs.csv").open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        strategy_count = len(reader.fieldnames) - 3
        rows = list(reader)
    stats = {}
    for mode in ("base", "fast", "placebo", "no_memory"):
        effect = [100 * (float(row[b]) - float(row[a])) for row in rows
                  if row["split"].lower() == "eval" and row["world"] == mode]
        mean = fmean(effect)
        radius = 1.96 * stdev(effect) / math.sqrt(len(effect))
        stats[mode] = {"n": len(effect), "b_minus_a_pp": mean,
                       "mc_95_interval_pp": [mean - radius, mean + radius]}
    return {"a": a, "b": b, "csv_rows": len(rows), "trajectories": len(rows) * strategy_count,
            "eval": stats}


def frame_evidence(run: Path) -> None:
    preview = run / "preview/pf45"
    screens = {}
    performance = {}
    for size in ("1152x720", "1920x1080"):
        expected = tuple(map(int, size.split("x")))
        frames = json.loads((preview / f"frames-{size}.json").read_text(encoding="utf-8"))
        for frame in frames:
            with (preview / frame["file"]).open("rb") as png:
                header = png.read(24)
            if header[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", header[16:24]) != expected:
                raise ValueError(f"PNG size mismatch: {frame['file']}")
            if frame["frame_from"] != 2 * (frame["step"] - 1) or frame["frame_to"] != frame["frame_from"] + 1:
                raise ValueError(f"Frame mapping mismatch: {frame['file']}")
            frame["file"] = "preview/pf45/" + frame["file"]
        screens[size] = frames
        performance[size] = json.loads((preview / f"perf-{size}.json").read_text(encoding="utf-8"))
    for path, obj in (("frame_map.json", screens), ("perf.json", performance),
                      ("local_validation_diagnostics.json", rejection_counts(run)),
                      ("pf45_reference_verification.json", reference_counts(run))):
        target = run / path
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(target)
    print("PF45_EVIDENCE_OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    frame_evidence(parser.parse_args().run)
