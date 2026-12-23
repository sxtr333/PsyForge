#!/usr/bin/env python3
"""One offline verification command for the delivered PsyForge lab and experiments."""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import tempfile
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from subprocess import TimeoutExpired
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import pf150_accept as native

REQUIRED = ("1152x720", "1920x1080")
SIZES = tuple(argument for size in ("850x620", *REQUIRED) for argument in ("--resolution", size))
XVFB = ("xvfb-run", "-a", "-s", "-screen 0 2200x1300x24 -nolisten tcp")
# Mode → (source, seed, step, displayed arms, documented map).
CAPTURE_CONTEXT = {
    "ref13-a": ("reference", 200000, 13, ["A"], None),
    "ref13-b": ("reference", 200000, 13, ["B"], None),
    "ref13-dual": ("reference", 200000, 13, ["A", "B"], None),
    "ref13-map": ("reference", 200000, 13, ["A", "B"], "R-01"),
    "ref14-dual": ("reference", 200000, 14, ["A", "B"], None),
    "local": ("ollama", 48001, 1, ["A", "B"], None),
    "life-fork": ("story", 150001, 2, ["A", "B"], None),
    "life-consequence": ("story", 150001, 4, ["A", "B"], None),
}


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def check_captures(folder: Path, size: str) -> dict:
    """Bind the required pictures to dimensions and the state reported by the running lab."""
    manifest = json.loads((folder / f"frames-{size}.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, list) or not all(isinstance(row, dict) for row in manifest):
        raise ValueError("invalid Godot frame manifest")
    expected_size = tuple(map(int, size.split("x")))
    artefacts = {}
    source_hash = fork_id = None
    for mode, context in CAPTURE_CONTEXT.items():
        match = [row for row in manifest if row.get("mode") == mode]
        if len(match) != 1:
            raise ValueError(f"{mode}: expected exactly one frame manifest entry")
        row = match[0]
        file = f"{size}-{mode}.png"
        origin, _, step, arms, _ = context
        if (tuple(row.get(key) for key in ("origin", "seed", "step", "arms", "panel_source")) != context
                or row.get("file") != file
                or (row.get("frame_from"), row.get("frame_to")) != (2 * step - 2, 2 * step - 1)):
            raise ValueError(f"{mode}: wrong file, source, step, arms, map or frame indices")
        digest = row.get("lab_data_sha256")
        if not _is_sha256(digest) or (source_hash is not None and source_hash != digest):
            raise ValueError(f"{mode}: missing or inconsistent lab input hash")
        source_hash = digest
        views = row.get("views")
        if (not isinstance(views, list)
                or not all(isinstance(view, dict) and isinstance(view.get("reply"), str)
                           and view["reply"].strip() for view in views)
                or [view.get("arm") for view in views] != arms):
            raise ValueError(f"{mode}: missing replies for the displayed arms")
        experiment = row.get("experiment")
        if origin == "reference" and experiment != "REF-v1":
            raise ValueError(f"{mode}: not the REF-v1 archive")
        if origin == "ollama" and (experiment != "LOCAL-v1.1" or not all(
                view.get("attempt_ref") and _is_sha256(view.get("request_sha")) for view in views)):
            raise ValueError(f"{mode}: lacks LOCAL-v1.1 attempt provenance")
        if origin == "story":
            if (not isinstance(experiment, str) or not experiment.startswith("roman-fork-")
                    or not _is_sha256(experiment.removeprefix("roman-fork-"))
                    or (fork_id is not None and fork_id != experiment)
                    or any(view.get("event_id") != f"E{step:03d}" for view in views)):
                raise ValueError(f"{mode}: not an event in the same simulated fork")
            fork_id = experiment
        data = (folder / file).read_bytes()
        if (data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                or not data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
                or struct.unpack(">II", data[16:24]) != expected_size):
            raise ValueError(f"{mode}: invalid PNG or wrong dimensions")
        png_hash = sha256(data).hexdigest()
        if any(previous["png_sha256"] == png_hash for previous in artefacts.values()):
            raise ValueError(f"{mode}: reuses a previous PNG")
        artefacts[mode] = {**row, "png_sha256": png_hash}
    return {"size": list(expected_size), "frames": artefacts}


def recording_fingerprints(archive: Path, local: Path) -> dict[str, str]:
    """Snapshot the recordings, not screenshots, locks, or user story variants."""
    snapshot = {}
    for label, root, paths in (
        ("archive", archive, [*archive.glob("*.json"), *(archive / "reference").rglob("*.json"),
                              *(archive / "local").rglob("*.json*")]),
        ("local-v11", local, list(local.rglob("*.json*"))),
    ):
        for path in sorted(paths):
            if path.suffix not in {".json", ".jsonl"}:
                continue
            name = f"{label}/{path.relative_to(root).as_posix()}"
            if path.is_symlink():
                snapshot[name] = "link:" + str(path.readlink())
            elif path.is_file():
                snapshot[name] = sha256(path.read_bytes()).hexdigest()
    return snapshot


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="new directory inside runs/pf150-current")
    args = parser.parse_args()
    out = (args.out or native.OUT / f"verify-{datetime.now():%Y%m%d-%H%M%S}").resolve()
    if not out.is_relative_to(native.OUT.resolve()) or out.exists():
        parser.error("--out must be a new directory inside runs/pf150-current")
    out.mkdir(parents=True)

    def py(tool: str, *options: str) -> list[str]:
        return [sys.executable, "-B", f"tools/{tool}.py", *options]

    def captures(size: str) -> list[str]:
        return [*XVFB, "./start-psyforge.sh", "case", "--case-id", "R-01", "--resolution", size,
                "--capture-dir", str(out / "window")]

    stages = [
        ("qwen-provenance", py("pf150_evidence", "--out", str(out / "qwen.json")), 25, False),
        ("ref", py("pf150_accept", *SIZES, "--out", str(out / "ref"), "--timeout", "60"), 150, True),
        ("local", py("pf150_local_accept", *SIZES, "--out", str(out / "local")), 150, True),
        ("story", py("pf150_story_accept", *SIZES, "--out", str(out / "story")), 180, False),
        ("story-edges", py("pf150_story_edges", *SIZES, "--out", str(out / "story-edges")), 270, False),
        ("desktop", py("pf150_fullscreen_accept", *SIZES, "--out", str(out / "desktop")), 145, False),
        ("run-edges", py("pf150_run_edges", "--out", str(out / "run-edges")), 160, False),
        ("archive-smoke", ["./start-psyforge.sh", "verify-case", "--run", str(native.ARCHIVE)], 100, False),
        ("offline-pilot", [sys.executable, "-B", "PF150/test_offline.py"], 25, False),
        ("regression", ["env", "PF150_NATIVE_NEGATIVE=1", "PF150_STORY_NATIVE_NEGATIVE=1",
                        sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-q"], 150, False),
        *((f"capture-{size}", captures(size), 50, True) for size in REQUIRED),
    ]
    report: list[dict] = []
    sources = native.ARCHIVE, native.OUT / "local-v11"
    source_errors = []
    try:
        before = recording_fingerprints(*sources)
    except OSError as exc:
        before = None
        source_errors.append(f"cannot fingerprint inputs before verification: {exc}")
    with tempfile.TemporaryDirectory(prefix="pf150-release-") as directory:
        temp = Path(directory)
        for name, command, timeout, capture_network in stages:
            started = monotonic()
            trace = temp / f"{name}.connect.log"
            argv = ["strace", "-f", "-e", "trace=connect", "-o", str(trace), *command] if capture_network else command
            errors = []
            print(f"PF150 {name}: running", flush=True)
            try:
                result = native.run_command(argv, temp, timeout)
                code, output = result.returncode, result.stdout
            except TimeoutExpired as exc:
                code, output = -1, exc.output or ""
                errors.append(f"timeout after {timeout:g}s")
            except OSError as exc:
                code, output = -1, str(exc)
            if isinstance(output, bytes):
                output = output.decode("utf-8", "replace")
            native.write_evidence(out / f"{name}.log", output.encode("utf-8"))
            if code != 0:
                errors.append(f"exit {code}; see {name}.log")
            if capture_network:
                if not trace.is_file():
                    errors.append("missing connect trace")
                else:
                    content = trace.read_bytes()
                    native.write_evidence(out / f"{name}.connect.log", content)
                    if b"AF_INET" in content:
                        errors.append("AF_INET connect observed in an offline workflow")
            if name.startswith("capture-") and code == 0:
                size = name.removeprefix("capture-")
                try:
                    captures_report = check_captures(out / "window", size)
                    native.write_evidence(out / f"captures-{size}.json", (json.dumps(
                        captures_report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
                except (OSError, ValueError, struct.error) as exc:
                    errors.append(str(exc))
            status = "FAIL" if errors else "PASS"
            report.append({"stage": name, "status": status, "seconds": round(monotonic() - started, 2),
                           "command": command, "errors": errors})
            native.write_evidence(out / "verification.json",
                                  (json.dumps({"status": "IN_PROGRESS", "stages": report}, ensure_ascii=False, indent=2)
                                   + "\n").encode("utf-8"))
            print(f"PF150 {name}: {status}" + (" — " + "; ".join(errors) if errors else ""), flush=True)
    started = monotonic()
    try:
        after = recording_fingerprints(*sources)
    except OSError as exc:
        after = None
        source_errors.append(f"cannot fingerprint inputs after verification: {exc}")
    changed = None if before is None or after is None else [
        key for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]
    source_errors.extend(f"recording changed: {name}" for name in (changed or []))
    integrity = {"before": before, "after": after, "changed": changed, "errors": source_errors}
    native.write_evidence(out / "source-integrity.json", (json.dumps(integrity, ensure_ascii=False, indent=2)
                                                          + "\n").encode("utf-8"))
    status = "FAIL" if source_errors else "PASS"
    report.append({"stage": "source-integrity", "status": status, "seconds": round(monotonic() - started, 2),
                   "errors": source_errors})
    state = "PASS" if all(row["status"] == "PASS" for row in report) else "FAIL"
    native.write_evidence(out / "verification.json",
                          (json.dumps({"status": state, "stages": report}, ensure_ascii=False, indent=2)
                           + "\n").encode("utf-8"))
    print(f"PF150 source-integrity: {status} — {len(before or {})} input files", flush=True)
    print(f"Evidence: {out}")
    return int(state != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
