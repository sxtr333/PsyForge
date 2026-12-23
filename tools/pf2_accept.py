#!/usr/bin/env python3
"""PF2 offline acceptance (SPEC section 7). From repo root: python tools/pf2_accept.py --offline"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GOLDEN_SHA256: dict[str, str] = {
    "runs/demo42/session.json": "a81a1994c0ecf4c5894aade0883b44d6e26b884c60561e598add308509974841",
    "PF2/reference/ten.json": "295d3155c67510059672d99bf55bdb1e1c6f36fb11137b7bad2027cca5674680",
    "PF2/White/session.json": "f66de8313a608c005710c6b1080d4f1d5c10e3a145f26371540f701fcbc7f77d",
}

SCRIPT_ERROR = re.compile(r"(?m)^\s*(?:SCRIPT ERROR|ERROR):")


@dataclass
class StepResult:
    name: str
    ok: bool
    seconds: float
    detail: str = ""
    skipped: bool = False


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _py() -> str:
    venv = ROOT / ".venv" / "bin" / "python"
    return str(venv) if venv.is_file() else sys.executable


def _run(
    name: str,
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 120.0,
    expect_code: int = 0,
    expect_substrings: tuple[str, ...] = (),
    forbid_script_error: bool = True,
) -> StepResult:
    started = time.monotonic()
    merged = {**os.environ, **(env or {})}
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd or ROOT,
            env=merged,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        tail = (exc.stdout or "") + (exc.stderr or "")
        return StepResult(name, False, time.monotonic() - started, f"timeout: {tail[-400:]}")
    log = (proc.stdout or "") + "\n" + (proc.stderr or "")
    ok = proc.returncode == expect_code
    if forbid_script_error and SCRIPT_ERROR.search(log):
        ok = False
    for sub in expect_substrings:
        if sub not in log:
            ok = False
    detail = ""
    if not ok:
        detail = log.strip()[-500:]
    return StepResult(name, ok, round(time.monotonic() - started, 2), detail)


def _record(fn: Callable[[], None], name: str) -> StepResult:
    started = time.monotonic()
    try:
        fn()
        return StepResult(name, True, round(time.monotonic() - started, 2))
    except Exception as exc:  # noqa: BLE001 — acceptance boundary
        return StepResult(name, False, round(time.monotonic() - started, 2), str(exc))


def _standing_actor_index(actor: str) -> int:
    return {"mother": 0, "self": 1, "brother": 2}.get(actor, 0)


def build_spatial_io_noop(session_path: Path, *, scenario_id: str = "quiet-v1") -> object:
    from psyforge.spatial.reducer import initial_objects
    from psyforge.spatial_io.io import hash_session_file
    from psyforge.spatial_io.models import (
        SpatialAction,
        SpatialBranches,
        SpatialDocument,
        SpatialObject,
        SpatialResult,
        SpatialSnapshot,
        expected_actor_for_tick,
    )

    session_path = session_path.resolve()
    n = len(json.loads(session_path.read_text(encoding="utf-8"))["branches"]["A"])

    def snapshot(tick: int) -> SpatialSnapshot:
        objects = tuple(
            SpatialObject(
                id=o.id,
                kind=o.kind,
                xyz=[o.xyz[0], o.xyz[1], o.xyz[2]],
                yaw_deg=o.yaw_deg,
                held_by=o.held_by,
            )
            for o in initial_objects()
        )
        return SpatialSnapshot(
            tick=tick,
            actor=expected_actor_for_tick(tick),
            objects=objects,
            action=SpatialAction(op="noop", object_id=None, target=None),
            result=SpatialResult(accepted=True, code="ok"),
            path=(),
        )

    stream = tuple(snapshot(i) for i in range(n))
    return SpatialDocument(
        version=2,
        scenario_id=scenario_id,
        run_id="pf2-accept",
        session_sha256=hash_session_file(session_path),
        units="m",
        branches=SpatialBranches(A=stream, B=stream),
    )


def spatial_io_to_godot_json(doc: object) -> dict:
    from psyforge.spatial_io.io import dump_document

    raw = json.loads(dump_document(doc).decode("utf-8"))

    def convert_frame(frame: dict) -> dict:
        out = dict(frame)
        out["actor"] = _standing_actor_index(frame["actor"])
        out["tick"] = int(frame["tick"]) + 1
        objs = []
        for obj in frame["objects"]:
            o = dict(obj)
            hb = o.get("held_by")
            if hb is not None:
                o["held_by"] = _standing_actor_index(hb)
            objs.append(o)
        out["objects"] = objs
        return out

    return {
        "version": raw["version"],
        "scenario_id": raw["scenario_id"],
        "run_id": raw["run_id"],
        "session_sha256": raw["session_sha256"],
        "units": raw["units"],
        "branches": {
            "A": [convert_frame(f) for f in raw["branches"]["A"]],
            "B": [convert_frame(f) for f in raw["branches"]["B"]],
        },
    }


def build_spatial_v2(session_path: Path, *, scenario_id: str = "quiet-v1-fixture") -> dict:
    """Minimal spatial.json v2 aligned with session frame count (noop objects, for Godot --spatial=)."""
    session_text = session_path.read_text(encoding="utf-8")
    session = json.loads(session_text)
    n = len(session["branches"]["A"])
    if len(session["branches"]["B"]) != n:
        raise ValueError("A/B length mismatch")

    def frame(tick_one_based: int) -> dict:
        return {
            "tick": tick_one_based,
            "actor": 0,
            "objects": [
                {
                    "id": "cube",
                    "kind": "cube",
                    "xyz": [0.80, 0.224, 0.98],
                    "yaw_deg": 0.0,
                    "held_by": None,
                },
                {
                    "id": "cylinder",
                    "kind": "cylinder",
                    "xyz": [-1.45, 0.224, -1.61],
                    "yaw_deg": 0.0,
                    "held_by": None,
                },
            ],
            "action": {"op": "noop", "object_id": None, "target": None},
            "result": {"accepted": True, "code": "ok"},
            "path": [],
        }

    branch_frames = [frame(i + 1) for i in range(n)]
    return {
        "version": 2,
        "scenario_id": scenario_id,
        "run_id": "pf2-accept-fixture",
        "session_sha256": hashlib.sha256(session_text.encode()).hexdigest(),
        "units": "m",
        "branches": {"A": branch_frames, "B": [dict(f) for f in branch_frames]},
    }


def check_golden_hashes() -> None:
    before = {rel: _sha256(ROOT / rel) for rel in GOLDEN_SHA256 if (ROOT / rel).is_file()}
    for rel, want in GOLDEN_SHA256.items():
        path = ROOT / rel
        if not path.is_file():
            raise FileNotFoundError(f"missing golden {rel}")
        got = before[rel]
        if got != want:
            raise ValueError(f"hash drift {rel}: {got} != {want}")
    after = {rel: _sha256(ROOT / rel) for rel in GOLDEN_SHA256 if (ROOT / rel).is_file()}
    if before != after:
        raise ValueError("golden files changed during accept run")


def _async_mock_v1_determinism() -> None:
    from psyforge.app import run_to_directory
    from psyforge.config import build_config

    async def _run() -> None:
        config = build_config("mock")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = root / "a", root / "b"
            await run_to_directory(config, 42, a, probe_local=False)
            await run_to_directory(config, 42, b, probe_local=False)
            for name in ("case.json", "events.jsonl", "session.json"):
                if (a / name).read_bytes() != (b / name).read_bytes():
                    raise ValueError(f"seed 42 mismatch in {name}")

    asyncio.run(_run())


def _async_mock_v1_no_http() -> None:
    from psyforge.app import run_to_directory
    from psyforge.config import build_config

    async def _run() -> None:
        post = AsyncMock()
        with patch("httpx.AsyncClient.post", post):
            with tempfile.TemporaryDirectory() as tmp:
                await run_to_directory(build_config("mock"), 9, Path(tmp) / "run", probe_local=False)
        if post.called:
            raise AssertionError("httpx.AsyncClient.post was called during mock run")

    asyncio.run(_run())


def _async_mock_v1_e2e() -> None:
    from psyforge import archive
    from psyforge.app import run_to_directory
    from psyforge.config import build_config

    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "quiet-77"
            await run_to_directory(build_config("mock"), 77, out, probe_local=False)
            pair = archive.load(out)
            if len(pair.a) != 10 or len(pair.b) != 10:
                raise ValueError("expected 10 ticks per branch")
            if not (out / "session.json").is_file():
                raise FileNotFoundError("session.json")

    asyncio.run(_run())


def _check_demo42_archive_integrity() -> None:
    from psyforge.archive import ArchiveError, load

    demo = ROOT / "runs" / "demo42"
    if not (demo / "session.json").is_file():
        raise FileNotFoundError("runs/demo42/session.json")
    spatial = demo / "spatial.json"
    meta_path = demo / "meta.json"
    if spatial.is_file() and meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sha = meta.get("sha256") or {}
        if not sha.get("spatial.json"):
            raise ArchiveError(
                "runs/demo42/spatial.json present but meta.json has no spatial sha256 "
                "(remove orphan spatial or re-save via archive.save)"
            )
    load(demo)


def _check_history_and_cli() -> None:
    from psyforge import archive
    from psyforge.app import run_to_directory
    from psyforge.config import build_config

    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "replay-check"
            await run_to_directory(build_config("mock"), 42, out, probe_local=False)
            pair = archive.load(out)
            if len(pair.a) != 10:
                raise ValueError("branch length")
            proc = subprocess.run(
                [_py(), "-m", "psyforge", "replay", str(out)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=60,
                errors="replace",
            )
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr or proc.stdout)

    asyncio.run(_run())


def _check_decision_changes_frame() -> None:
    from pfkit.contracts import Decision
    from psyforge import roles, world
    from psyforge.config import build_config

    case = world.make_case(42)
    past_a = list(world.opening(case, "A"))
    base_line = None
    swapped_line = None
    while len(past_a) < 3:
        view = world.observe(case, "A", tuple(past_a))
        d = roles.mock(view)
        if view.tick == 2 and view.allowed == ("offer",):
            base_line = d.line
            d2 = Decision(
                action="offer",
                slot="20:00",
                line=d.line,
                mood=d.mood,
                dx=d.dx,
                dz=d.dz,
                yaw=d.yaw,
            )
            swapped_line = d2.line
            rec = world.apply(case, "A", tuple(past_a), d2, "mock")
        else:
            rec = world.apply(case, "A", tuple(past_a), d, "mock")
        past_a.append(rec)
    if base_line is None:
        raise RuntimeError("tick 2 offer not reached on branch A")
    view2 = world.observe(case, "A", tuple(past_a[:2]))
    d_base = roles.mock(view2)
    rec_base = world.apply(case, "A", tuple(past_a[:2]), d_base, "mock")
    view2b = world.observe(case, "A", tuple(past_a[:2]))
    d_alt = roles.mock(view2b)
    d_alt = Decision(
        action="offer",
        slot="20:00",
        line=d_alt.line,
        mood=d_alt.mood,
        dx=d_alt.dx,
        dz=d_alt.dz,
        yaw=d.yaw,
    )
    rec_alt = world.apply(case, "A", tuple(past_a[:2]), d_alt, "mock")
    if rec_base.public.line == rec_alt.public.line and "20:00" not in rec_alt.public.line:
        raise ValueError("offer slot substitution did not change exported frame")
    _ = build_config  # ensure config importable for CLI stack


def _async_stub_http_path() -> None:
    from pfkit.contracts import Decision
    from psyforge import roles
    from psyforge.app import _decide, run_to_directory
    from psyforge.config import build_config

    async def fake_decide(config, actor, view, state, **kw):
        decision = roles.mock(view)
        if view.tick == 2 and actor == "self" and view.allowed == ("offer",):
            decision = Decision(
                action="offer",
                slot="20:00",
                line=decision.line,
                mood=decision.mood,
                dx=decision.dx,
                dz=decision.dz,
                yaw=decision.yaw,
            )
        return decision, "ollama", ()

    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("psyforge.app._decide", side_effect=fake_decide):
                out = root / "stub"
                await run_to_directory(build_config("local"), 42, out, probe_local=False)
            session = json.loads((out / "session.json").read_text(encoding="utf-8"))
            line = session["branches"]["A"][2]["line"]
            if "20:00" not in line:
                raise ValueError("stub HTTP path did not affect session frame")

    asyncio.run(_run())


def _async_batch_series() -> None:
    from psyforge.app import run_to_directory
    from psyforge.config import build_config
    from psyforge.study import summarize

    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "series"
            base.mkdir()
            pairs = []
            for i in range(3):
                out = base / f"quiet-{100 + i}"
                pairs.append(await run_to_directory(build_config("mock"), 100 + i, out, probe_local=False))
            summary = summarize(tuple(pairs))
            if summary["n_total"] != 3:
                raise ValueError("batch count")
            if not isinstance(summary["delta_pp"], (int, float)):
                raise ValueError("delta_pp missing")

    asyncio.run(_run())


def _check_negatives() -> None:
    from pfkit.contracts import Failure
    from psyforge.archive import ArchiveError, load
    import httpx
    from psyforge.providers import request, set_test_transport
    from pfkit.contracts import Prompt, Route

    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "empty"
        bad.mkdir()
        try:
            load(bad)
        except ArchiveError:
            pass
        else:
            raise AssertionError("expected ArchiveError on empty dir")

    route = Route(backend="ollama", model="qwen2.5:7b-instruct", timeout_s=5.0, max_tokens=64)
    prompt = Prompt(system="s", user="u")

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "nope"})

    set_test_transport(httpx.MockTransport(handler))

    async def _auth_fail() -> None:
        try:
            await request(route, prompt, allow_cloud=False, max_attempts=1)
        except Failure as exc:
            if exc.code not in {"auth", "http_error", "invalid_json"}:
                raise ValueError(f"unexpected failure code {exc.code}") from exc
        else:
            raise AssertionError("expected Failure on 401")

    asyncio.run(_auth_fail())
    set_test_transport(None)


def _check_v2_reducer_import() -> None:
    try:
        from psyforge.spatial.reducer import initial_objects, reduce_step  # noqa: F401
    except ImportError as exc:
        raise ImportError("psyforge.spatial.reducer required for mock v2") from exc


def _check_spatial_io_roundtrip() -> None:
    from psyforge.spatial_io.io import load_document

    with tempfile.TemporaryDirectory() as tmp:
        from psyforge.app import run_to_directory
        from psyforge.config import build_config

        async def _run() -> Path:
            out = Path(tmp) / "spatial-io"
            await run_to_directory(build_config("mock"), 42, out, probe_local=False)
            return out / "session.json"

        session = asyncio.run(_run())
        doc = build_spatial_io_noop(session)
        spatial_path = Path(tmp) / "spatial.json"
        from psyforge.spatial_io.io import dump_document

        spatial_path.write_bytes(dump_document(doc))
        load_document(spatial_path, session_path=session)


def _godot_exe() -> str:
    from psyforge.godot import find_godot

    return find_godot()


def _inspect_session_ticks(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    n = len(data["branches"]["A"])
    return n * 2


def check_godot_white(session: Path, *, spatial: Path | None = None, marker: str | None = None) -> StepResult:
    exe = _godot_exe()
    n = _inspect_session_ticks(session)
    want = marker or f"PF2 REPLAY OK {n}"
    cmd = [
        exe,
        "--headless",
        "--path",
        str(ROOT / "PsyForgeWhite"),
        "-s",
        "verify_pf2.gd",
        "--",
        f"--session={session.resolve()}",
    ]
    if spatial and spatial.is_file():
        cmd.append(f"--spatial={spatial.resolve()}")
    return _run("godot/" + session.name, cmd, timeout=150.0, expect_substrings=(want,))


def check_godot_invalid() -> StepResult:
    exe = _godot_exe()
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        f.write('{"roles":["X"],"branches":{"A":[],"B":[]}}')
        bad = Path(f.name)
    try:
        return _run(
            "godot/invalid_session",
            [
                exe,
                "--headless",
                "--path",
                str(ROOT / "PsyForgeWhite"),
                "-s",
                "verify_pf2.gd",
                "--",
                f"--session={bad.resolve()}",
            ],
            timeout=45.0,
            expect_code=2,
            forbid_script_error=False,
        )
    finally:
        bad.unlink(missing_ok=True)


def _check_godot_bin_ignores_non_executable() -> None:
    from psyforge.godot import find_godot

    with tempfile.TemporaryDirectory() as tmp:
        fake = Path(tmp) / "not-godot"
        fake.write_text("# not an executable\n", encoding="utf-8")
        prev = os.environ.get("GODOT_BIN")
        os.environ["GODOT_BIN"] = str(fake)
        try:
            exe = find_godot()
        finally:
            if prev is None:
                os.environ.pop("GODOT_BIN", None)
            else:
                os.environ["GODOT_BIN"] = prev
    resolved_fake = str(fake.resolve())
    if exe == resolved_fake:
        raise ValueError("find_godot must not return non-executable GODOT_BIN")
    if not os.access(exe, os.X_OK):
        raise ValueError(f"find_godot returned non-executable {exe}")


def run_offline() -> list[StepResult]:
    results: list[StepResult] = []

    results.append(_record(check_golden_hashes, "g1_golden_hashes"))
    results.append(_record(_check_demo42_archive_integrity, "demo42_archive"))
    results.append(_record(_async_mock_v1_e2e, "mock_v1_e2e"))
    results.append(_record(_async_mock_v1_determinism, "mock_v1_same_seed"))
    results.append(_record(_async_mock_v1_no_http, "mock_v1_no_http"))
    results.append(_record(_check_history_and_cli, "history_replay_cli"))
    results.append(_record(_check_decision_changes_frame, "decision_frame"))
    results.append(_record(_async_stub_http_path, "stub_http_session"))
    results.append(_record(_async_batch_series, "batch_series"))
    results.append(_record(_check_negatives, "negatives_archive_provider"))
    results.append(_record(_check_v2_reducer_import, "mock_v2_reducer"))
    results.append(_record(_check_spatial_io_roundtrip, "spatial_io_v2"))

    ten = ROOT / "PF2" / "reference" / "ten.json"
    godot_session = ten if ten.is_file() else None
    if godot_session is None:
        results.append(StepResult("godot/reference", False, 0.0, "missing PF2/reference/ten.json"))
    else:
        results.append(check_godot_white(godot_session))

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        from psyforge.app import run_to_directory
        from psyforge.config import build_config

        async def _fresh() -> Path:
            out = tmp_path / "godot-mock"
            await run_to_directory(build_config("mock"), 42, out, probe_local=False)
            return out / "session.json"

        session_copy = asyncio.run(_fresh())
        results.append(check_godot_white(session_copy))
        spatial_path = tmp_path / "spatial.json"
        io_doc = build_spatial_io_noop(session_copy)
        from psyforge.spatial_io.io import dump_document

        spatial_path.write_bytes(dump_document(io_doc))
        results.append(
            check_godot_white(
                session_copy,
                spatial=spatial_path,
                marker=f"PF2 REPLAY OK {_inspect_session_ticks(session_copy)}",
            )
        )
    results.append(check_godot_invalid())
    results.append(_record(_check_godot_bin_ignores_non_executable, "godot/bin_sanity"))

    if not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        results.append(
            StepResult("capture_png", True, 0.0, "SKIP: no graphical session", skipped=True)
        )
    else:
        results.append(
            StepResult(
                "capture_png",
                True,
                0.0,
                "SKIP: pf2_accept does not run window capture (see PF2/pf.py capture)",
                skipped=True,
            )
        )

    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="run mandatory offline acceptance")
    args = parser.parse_args(argv)
    if not args.offline:
        parser.error("only --offline is supported")
    results = run_offline()
    mandatory_ok = True
    for row in results:
        tag = "SKIP" if row.skipped else ("PASS" if row.ok else "FAIL")
        print(tag, row.name, row.seconds, row.detail[:120] if row.detail else "")
        if not row.skipped and not row.ok:
            mandatory_ok = False
    if mandatory_ok:
        print("PF2 OFFLINE OK")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())