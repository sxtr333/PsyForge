"""Launch PF6 observation player and serve read-only boot bundles.

Godot opens ``res://pf6/lab_main.gd``. No model traffic from this module.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
    __package__ = "psyforge.pf6"

from psyforge.pf6.catalog import load_bundle
from psyforge.pf6.paths import DEFAULT_OUT, resolve_out


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def boot_payload(out: Path | None = None) -> dict:
    """Offline bundle for the home screen and player."""
    out_path = resolve_out(out)
    bundle = load_bundle(out_path)
    scene = out_path / "constellation.json"
    if scene.is_file():
        branch = json.loads(scene.read_text(encoding="utf-8"))
        bundle = dict(bundle)
        bundle["source"] = "constellation"
        bundle["display"] = "Энди · расстановка"
        from psyforge.pf6.client_map import build_map
        from psyforge.pf6.lives import build as build_lives

        return {
            "schema": "psyforge.pf6.boot/1",
            "bundle": bundle,
            "focus_branch": branch,
            "client_map": build_map(),
            "lives": build_lives(),
            "status_line": "Карта, поле и две жизни на одно внешнее событие.",
        }
    pick = bundle.get("default_pick") or {}
    seed, arm = pick.get("seed"), pick.get("arm")
    branch = None
    if seed is not None and arm is not None:
        for record in bundle["records"]:
            if record.get("seed") == seed and record.get("arm") == arm:
                branch = record
                break
    return {
        "schema": "psyforge.pf6.boot/1",
        "bundle": bundle,
        "focus_branch": branch,
        "status_line": _status_line(bundle),
    }


def _status_line(bundle: dict) -> str:
    trust = bundle.get("trust") or {}
    source = bundle.get("source") or "пусто"
    if trust.get("using_fixture"):
        return f"Источник: TEST fixture · LOCAL: {trust.get('reason')}"
    issues = trust.get("local_chain_issues") or []
    if any("reserved" in str(x) or "uncertain" in str(x).lower() for x in issues):
        return f"Источник: {source} · граница доверия: reserved/UNCERTAIN в attempts"
    return f"Источник: {source} · записей: {bundle.get('stats', {}).get('records', 0)}"


def launch(
    godot: str,
    *,
    out: Path | None = None,
    headless: bool = False,
    resolution: str | None = None,
    capture_dir: Path | None = None,
) -> int:
    out_path = resolve_out(out or DEFAULT_OUT)
    with TemporaryDirectory(prefix="psyforge-pf6-") as work:
        folder = Path(work)
        payload = boot_payload(out_path)
        boot_path = folder / "boot.json"
        _write(boot_path, payload)
        args = [
            godot,
            "--path",
            str(ROOT / "PsyForgeWhite"),
            "--script",
            "res://pf6/lab_main.gd",
        ]
        if headless:
            args.append("--headless")
        else:
            args.extend(["--max-fps", "60"])
        if resolution:
            args.extend(["--resolution", resolution])
        args.extend(
            [
                "--",
                f"--pf6-out={out_path}",
                f"--boot={boot_path}",
                f"--python={sys.executable}",
                f"--workspace={ROOT}",
            ]
        )
        if qa_dir := os.environ.get("PSYFORGE_PF6_QA_DIR"):
            qa = Path(qa_dir).resolve()
            qa.mkdir(parents=True, exist_ok=True)
            args.append(f"--qa={qa}")
        if headless:
            args.append("--verify=1")
        if capture_dir:
            capture_dir.mkdir(parents=True, exist_ok=True)
            args.append(f"--capture={capture_dir.resolve()}")
        return subprocess.run(args, cwd=ROOT, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--resolution")
    parser.add_argument("--capture-dir", type=Path)
    parser.add_argument("--boot-out", type=Path, help="write boot JSON and exit")
    parser.add_argument("--dump-bundle", action="store_true")
    args = parser.parse_args(argv)
    payload = boot_payload(args.out)
    if args.boot_out:
        _write(args.boot_out, payload)
        print(args.boot_out)
        return 0
    if args.dump_bundle:
        print(json.dumps(payload, ensure_ascii=False, indent=2)[:4000])
        return 0
    from psyforge.godot import find_godot

    return launch(
        find_godot(),
        out=args.out,
        headless=args.headless,
        resolution=args.resolution,
        capture_dir=args.capture_dir,
    )


if __name__ == "__main__":
    raise SystemExit(main())
