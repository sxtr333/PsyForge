#!/usr/bin/env python3
"""Automated visual gate: render studio PNG + contrast + HUD whisker heuristic."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT = ROOT / ".pf2-local" / "gate-studio.png"


def _godot() -> str:
    from psyforge.godot import find_godot

    return find_godot()


def _luma(im, x0, y0, x1, y1) -> float:
    w, h = im.get_width(), im.get_height()
    total = 0.0
    n = 0
    for y in range(max(0, y0), min(h, y1)):
        for x in range(max(0, x0), min(w, x1)):
            c = im.get_pixel(x, y)
            total += 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b
            n += 1
    return total / max(1, n)


def _whisker_score(im) -> float:
    """Fraction of mid-viewport pixels that look like thin blue HUD lines."""
    w, h = im.get_width(), im.get_height()
    hits = 0
    n = 0
    for y in range(int(h * 0.25), int(h * 0.75), 3):
        for x in range(int(w * 0.2), int(w * 0.8), 3):
            c = im.get_pixel(x, y)
            n += 1
            if c.b > 0.45 and c.b > c.r * 1.35 and c.b > c.g * 1.1 and c.r < 0.35:
                hits += 1
    return hits / max(1, n)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "DISPLAY": os.environ.get("DISPLAY", ":0")}
    exe = _godot()
    proc = subprocess.run(
        [
            exe,
            "--path",
            str(ROOT / "PsyForgeWhite"),
            "-s",
            "render_check.gd",
            "--",
            f"--out={out.resolve()}",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    log = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        print("VISUAL GATE FAIL (godot)", file=sys.stderr)
        print(log[-800:], file=sys.stderr)
        return proc.returncode or 1
    try:
        from PIL import Image  # type: ignore[import-untyped]
    except ImportError:
        print("VISUAL GATE OK (render only, no PIL)", out)
        return 0
    im = Image.open(out).convert("RGB")
    w, h = im.size
    wall = _luma(im, 0, int(h * 0.2), int(w * 0.12), int(h * 0.85))
    body = _luma(im, int(w * 0.42), int(h * 0.28), int(w * 0.58), int(h * 0.72))
    delta = abs(wall - body) * 255
    whisk = _whisker_score(im)
    print(f"VISUAL GATE wall/body={delta:.1f} whisker={whisk:.4f} path={out}")
    if delta < 12:
        print("FAIL: contrast too low", file=sys.stderr)
        return 7
    if whisk > 0.012:
        print("FAIL: suspicious blue streaks (HUD whiskers?)", file=sys.stderr)
        return 8
    return 0


if __name__ == "__main__":
    raise SystemExit(main())