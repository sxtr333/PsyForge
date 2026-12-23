#!/usr/bin/env python3
"""PF3 offline acceptance (does not invoke itself)."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run(cmd: list[str]) -> int:
    print("+", " ".join(cmd))
    return subprocess.run(cmd, cwd=ROOT).returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if not args.offline:
        print("только --offline", file=sys.stderr)
        return 2

    py = ROOT / ".venv" / "bin" / "python"
    if not py.is_file():
        py = Path(sys.executable)

    steps: list[tuple[str, list[str]]] = [
        ("unit tests", [str(py), "-m", "unittest", "discover", "-s", "tests", "-q"]),
        ("pf2 offline", [str(py), str(ROOT / "tools" / "pf2_accept.py"), "--offline"]),
        ("pf3 oracle", [str(py), "-m", "unittest", "discover", "-s", "PF3", "-p", "test_*.py", "-q"]),
        ("pf3 score/family/lab", [str(py), "-m", "unittest", "discover", "-s", "tests/pf3_score", "-q"]),
        ("pf3 family", [str(py), "-m", "unittest", "discover", "-s", "tests/pf3_family", "-q"]),
        ("pf3 lab seeds", [str(py), "-m", "unittest", "discover", "-s", "tests/pf3_lab", "-q"]),
    ]
    bundle_dir = ROOT / "runs" / "pf3-20261213-arch"
    compare = bundle_dir / "compare.json"
    if not compare.is_file():
        subprocess.run(
            [str(py), "-m", "psyforge", "compare", "--build-only", "--out", str(bundle_dir)],
            cwd=ROOT,
            check=False,
        )
    if compare.is_file():
        steps.append(
            (
                "compare bundle",
                [str(py), "-c", f"import json; json.load(open('{compare}'))"],
            )
        )

    godot = None
    try:
        from psyforge.godot import find_godot

        godot = find_godot()
    except SystemExit:
        pass

    verify_pf2 = ROOT / "PsyForgeWhite" / "verify_pf2.gd"
    if godot and verify_pf2.is_file():
        steps.append(
            (
                "godot verify_pf2 headless",
                [
                    godot,
                    "--path",
                    str(ROOT / "PsyForgeWhite"),
                    "--headless",
                    "-s",
                    "res://verify_pf2.gd",
                    "--",
                    f"--session={ROOT / 'runs/local-objects-23/session.json'}",
                    f"--spatial={ROOT / 'runs/local-objects-23/spatial.json'}",
                ],
            )
        )

    def run_timed(cmd: list[str], timeout_s: float = 45.0) -> int:
        print("+", " ".join(cmd), f"(timeout {timeout_s}s)")
        try:
            proc = subprocess.run(cmd, cwd=ROOT, timeout=timeout_s)
            return int(proc.returncode)
        except subprocess.TimeoutExpired:
            print(f"TIMEOUT after {timeout_s}s")
            return 124

    for name, cmd in steps:
        code = (
            run_timed(cmd, timeout_s=20.0)
            if godot and cmd and cmd[0] == godot
            else run(cmd)
        )
        if code != 0:
            print(f"FAIL: {name} exit {code}")
            return code

    run23 = ROOT / "runs" / "local-objects-23" / "objects_analysis.json"
    if not run23.is_file():
        subprocess.run(
            [
                str(py),
                "-c",
                "from pathlib import Path; from psyforge.study.objects_run import write_analysis_sidecar; write_analysis_sidecar(Path('runs/local-objects-23'))",
            ],
            cwd=ROOT,
            check=True,
        )

    print("PF3 OFFLINE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())