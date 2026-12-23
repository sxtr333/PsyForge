#!/usr/bin/env python3
"""PF4 offline acceptance (does not invoke Ollama)."""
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
    parser.add_argument("--run", type=Path, default=None, help="optional PF4 RUN for index path checks")
    args = parser.parse_args()
    if not args.offline:
        print("только --offline", file=sys.stderr)
        return 2

    py = ROOT / ".venv" / "bin" / "python"
    if not py.is_file():
        py = Path(sys.executable)

    steps: list[tuple[str, list[str]]] = [
        ("pf4 cross/negative", [str(py), "-m", "unittest", "discover", "-s", "tests/pf4", "-q"]),
        ("PF4 engine oracle", [str(py), "-m", "unittest", "discover", "-s", "PF4", "-p", "test_engine.py", "-q"]),
        (
            "pf4_check",
            [str(py), str(ROOT / "tools" / "pf4_check.py"), "--offline"]
            + ([ "--run", str(args.run.resolve())] if args.run else []),
        ),
    ]

    run_dir = args.run
    if run_dir is None:
        from psyforge.pf4.paths import default_run_dir

        candidate = default_run_dir()
        if (candidate / "index.json").is_file():
            run_dir = candidate

    if run_dir is not None and (run_dir / "index.json").is_file():
        steps.append(
            (
                "verify-case",
                [str(py), "-m", "psyforge", "verify-case", "--run", str(run_dir.resolve())],
            )
        )

    for name, cmd in steps:
        code = run(cmd)
        if code != 0:
            print(f"FAIL: {name} exit {code}")
            return code

    print("PF4 OFFLINE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())