"""Simulation orchestration and CLI helpers."""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from pfkit.contracts import Decision, Failure, ORDER, Pair, Record, Reply, Route
from pfkit.contracts import Actor

from psyforge import archive, providers, roles, study, world
from psyforge.config import AppConfig, build_config, route_for_actor


@dataclass
class CallMeta:
    branch: str
    tick: int
    source: str
    attempts: int
    elapsed_ms: int
    input_tokens: int | None
    output_tokens: int | None
    error: str | None = None


@dataclass
class RunState:
    calls: list[CallMeta] = field(default_factory=list)
    http_spent: int = 0


def _fallback_decision() -> Decision:
    return Decision(action="pass", slot=None, line="Пауза.", mood="ожидание", dx=0.0, dz=0.0, yaw=0.0)


async def _decide(
    config: AppConfig,
    actor: Actor,
    view,
    state: RunState,
    *,
    max_attempts_per_turn: int = 2,
) -> tuple[Decision, str, tuple[str, ...]]:
    route = route_for_actor(config, actor)
    attempts_cap = max_attempts_per_turn
    if config.max_requests is not None:
        remaining = config.max_requests - state.http_spent
        if remaining <= 0:
            raise Failure("budget", 0)
        attempts_cap = min(max_attempts_per_turn, remaining)
    elif config.profile in ("mock", "local"):
        remaining_pair = config.budget_per_pair - state.http_spent
        if remaining_pair <= 0:
            raise Failure("budget", 0)
        attempts_cap = min(max_attempts_per_turn, remaining_pair)

    prompt = roles.build(view)
    try:
        reply: Reply = await providers.request(
            route,
            prompt,
            allow_cloud=config.allow_cloud,
            max_attempts=attempts_cap,
        )
        state.http_spent += reply.attempts
        return reply.decision, route.backend, ()
    except Failure as exc:
        state.http_spent += exc.attempts
        if exc.code in {"config", "auth", "model_missing", "cloud_denied", "budget"}:
            raise
        return _fallback_decision(), "fallback", (exc.code,)


async def run_branch(
    config: AppConfig,
    case,
    branch: str,
    state: RunState,
) -> tuple[Record, ...]:
    past: list[Record] = list(world.opening(case, branch))
    while len(past) < 10:
        view = world.observe(case, branch, tuple(past))
        route = route_for_actor(config, view.actor)
        if route.backend == "mock":
            decision = roles.mock(view)
            source = "mock"
            flags = ()
            meta = CallMeta(
                branch=branch,
                tick=view.tick,
                source="mock",
                attempts=0,
                elapsed_ms=0,
                input_tokens=None,
                output_tokens=None,
            )
        else:
            try:
                decision, source, flags = await _decide(config, view.actor, view, state)
                meta = CallMeta(
                    branch=branch,
                    tick=view.tick,
                    source=source,
                    attempts=1,
                    elapsed_ms=0,
                    input_tokens=None,
                    output_tokens=None,
                    error=flags[0] if flags else None,
                )
            except Failure as exc:
                raise SystemExit(f"Остановка: {exc.code}") from exc
        rec = world.apply(case, branch, tuple(past), decision, source, flags)
        state.calls.append(meta)
        past.append(rec)
    return tuple(past)


async def simulate_pair(
    config: AppConfig,
    seed: int,
    *,
    probe_local: bool = True,
    scenario: str = "quiet",
) -> tuple[Pair, list[CallMeta], object | None]:
    if scenario in ("objects", "shared-table", "objects-study", "objects-study-v1"):
        from psyforge.spatial_sim import simulate_pair_objects

        pair, calls, branch_cmds, spatial_run = await simulate_pair_objects(
            config, seed, probe_local=probe_local, scenario=scenario
        )
        return pair, calls, (branch_cmds, spatial_run)

    if config.profile == "local" and probe_local:
        model = config.local_model
        ok = await providers.probe_ollama_model(model)
        if not ok:
            raise SystemExit(f"Локальная модель недоступна на 127.0.0.1:11434: {model}")

    case = world.make_case(seed)
    state = RunState()
    a = await run_branch(config, case, "A", state)
    b = await run_branch(config, case, "B", state)
    pair = Pair(case=case, a=a, b=b)
    return pair, state.calls, None


def _scenario_version(scenario: str) -> str:
    if scenario in ("objects-study", "objects-study-v1"):
        return "objects-study-v1"
    if scenario in ("objects", "shared-table"):
        return "objects-v1"
    return "quiet-v1"


def _metadata(
    config: AppConfig,
    pair: Pair,
    calls: list[CallMeta],
    summary: dict,
    run_id: str,
    *,
    scenario: str = "quiet",
) -> dict:
    routes_json = {k: config.routes[k].model_dump(mode="json") for k in config.routes}
    call_rows = [
        {
            "branch": c.branch,
            "tick": c.tick,
            "source": c.source,
            "attempts": c.attempts,
            "elapsed_ms": c.elapsed_ms,
            "input_tokens": c.input_tokens,
            "output_tokens": c.output_tokens,
            "error": c.error,
        }
        for c in calls
    ]
    return {
        "run_id": run_id,
        "scenario_version": _scenario_version(scenario),
        "code_version": "unknown",
        "routes": routes_json,
        "prompt_hashes": roles.prompt_hashes(),
        "calls": call_rows,
        "summary": summary,
        "spatial": None,
    }


async def run_to_directory(
    config: AppConfig,
    seed: int,
    out: Path,
    *,
    probe_local: bool = True,
    scenario: str = "quiet",
) -> Pair:
    run_id = out.name or uuid.uuid4().hex[:12]
    pair, calls, spatial_extra = await simulate_pair(
        config, seed, probe_local=probe_local, scenario=scenario
    )
    spatial_doc = None
    pre_meta = _metadata(config, pair, calls, {}, run_id, scenario=scenario)
    if scenario in ("objects", "shared-table", "objects-study", "objects-study-v1"):
        from psyforge.spatial_export import pair_to_spatial_document
        from psyforge.spatial_io.io import hash_session_bytes
        from psyforge.lab.objects import summarize_objects
        from psyforge.study.objects_run import pair_from_spatial_document

        session_bytes = __import__("json").dumps(
            archive.export_session(pair), ensure_ascii=False, indent=2
        ).encode("utf-8") + b"\n"
        branch_commands = None
        if spatial_extra is not None:
            branch_commands, spatial_run = spatial_extra
            pre_meta["spatial"] = {
                "sources": spatial_run.spatial_sources,
                "reject_codes": [c for c in spatial_run.spatial_errors if c],
            }
        spatial_doc = pair_to_spatial_document(
            pair,
            run_id=run_id,
            session_sha256=hash_session_bytes(session_bytes),
            scenario_id="shared-table",
            mock_spatial_ops=config.profile == "mock" and branch_commands is None,
            branch_commands=branch_commands,
        )
        obj_pair = pair_from_spatial_document(
            spatial_doc, pre_meta, pair.case.seed
        )
        summary = summarize_objects((obj_pair,))
    else:
        summary = study.summarize((pair,))
    meta = _metadata(config, pair, calls, summary, run_id, scenario=scenario)
    if pre_meta.get("spatial") is not None:
        meta["spatial"] = pre_meta["spatial"]
    archive.save(out, pair, meta, spatial=spatial_doc)
    if scenario in ("objects", "shared-table", "objects-study", "objects-study-v1"):
        from psyforge.study.objects_run import write_analysis_sidecar

        try:
            write_analysis_sidecar(out)
        except OSError:
            pass
    return pair


def launch_godot(
    session_path: Path,
    *,
    viewer: str = "classic",
    spatial_path: Path | None = None,
) -> None:
    from psyforge.godot import launch_viewer

    launch_viewer(session_path, viewer=viewer, spatial_path=spatial_path)


async def cmd_run(args) -> int:
    config = build_config(
        args.profile,
        routes_file=Path(args.routes) if args.routes else None,
        allow_cloud=args.allow_cloud,
        max_requests=args.max_requests,
    )
    out = Path(args.out)
    print(f"Профиль {config.profile}, seed={args.seed}, каталог {out}")
    scenario = getattr(args, "scenario", "quiet")
    pair = await run_to_directory(
        config,
        args.seed,
        out,
        probe_local=args.profile == "local",
        scenario=scenario,
    )
    scen = getattr(args, "scenario", "quiet")
    if scen in ("objects", "shared-table", "objects-study", "objects-study-v1"):
        delta = __import__("json").loads((out / "summary.json").read_text())["delta_pp"]
    else:
        delta = study.summarize((pair,))["delta_pp"]
    print(f"Готово: {out} | valid summary delta_pp={delta}")
    viewer = getattr(args, "viewer", "classic")
    if args.view:
        spatial = (Path(args.spatial) if getattr(args, "spatial", None) else None)
        launch_godot(out / "session.json", viewer=viewer, spatial_path=spatial)
    return 0


def cmd_replay(args) -> int:
    directory = Path(args.directory)
    pair = archive.load(directory)
    print(f"Повтор: {directory} ({pair.case.case_id})")
    viewer = getattr(args, "viewer", "white")
    if args.view:
        spatial = Path(args.spatial) if getattr(args, "spatial", None) else directory / "spatial.json"
        sp = spatial if spatial.is_file() else None
        launch_godot(directory / "session.json", viewer=viewer, spatial_path=sp)
    return 0


def cmd_studio(_args) -> int:
    from psyforge.godot import launch_viewer

    return launch_viewer(Path(), viewer="white", studio=True)


async def cmd_lab(args) -> int:
    import json

    from psyforge.experiments.objects_study import run_full_study

    out = Path(args.out)
    plan = Path(args.plan) if args.plan else None
    if args.scenario not in ("objects", "objects-study", "objects-study-v1"):
        raise SystemExit(f"неподдерживаемый сценарий lab: {args.scenario}")
    result = await run_full_study(out, plan)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_case(args) -> int:
    from psyforge.pf4.analysis import write_local_analysis
    from psyforge.pf4.blind import write_blind_html
    from psyforge.pf4.index import build_index
    from psyforge.pf4.local_pilot import run_local_pilot
    from psyforge.pf4.next_protocol import write_next_protocol
    from psyforge.pf4.paths import default_run_dir, latest_verified_run
    from psyforge.pf4.reference import build_reference
    from psyforge.pf4.run_bootstrap import bootstrap_run
    from psyforge.godot import launch_case

    legacy_input = any((args.run is not None, args.scene is not None, args.story_save is not None,
                        args.local_v11 is not None, args.init, args.reference, args.pilot,
                        args.build_only, args.perf_out is not None))
    if args.case_id == "P-01-LAB" and legacy_input:
        raise SystemExit("P-01-LAB нельзя открыть вместе с параметрами архива PF4/PF150.")
    if args.chapter and (legacy_input or args.case_id in {"R-01", "PF150"}):
        raise SystemExit("--chapter относится только к P-01-LAB.")
    # PF6 observation player is the default for bare `case`.
    # PF5 workshop stays on explicit --chapter (and optional --case-id P-01-LAB).
    use_pf6 = (
        not legacy_input
        and args.chapter is None
        and args.case_id in (None, "P-01-LAB")
        # Bare headless checks retain the PF4/PF150 archive diagnostic.
        and (not args.headless or args.pf6_out or args.capture_dir or args.case_id)
    )
    use_pf5 = bool(args.chapter) and args.case_id in (None, "P-01-LAB")

    if use_pf6 and not use_pf5:
        from pathlib import Path as _Path

        pf6_out = getattr(args, "pf6_out", None) or (_Path(ROOT) / "runs" / "pf6-first")
        print(f"PF6 player: {pf6_out}", flush=True)
        return launch_case(
            None,
            headless=args.headless,
            capture_dir=args.capture_dir,
            resolution=args.resolution,
            pf6_out=pf6_out,
        )

    if args.init:
        rid = args.run_id or __import__("psyforge.pf4.paths", fromlist=["new_run_id"]).new_run_id()
        run_dir = ROOT / "runs" / rid
        bootstrap_run(run_dir)
        print(run_dir)
        return 0
    rebuild = args.build_only or args.reference or args.pilot
    run_dir = args.run or (default_run_dir() if rebuild else latest_verified_run())
    idx_path = None if run_dir is None else run_dir / "index.json"
    if run_dir is not None and not run_dir.is_dir():
        raise SystemExit(f"RUN не найден: {run_dir}")
    if rebuild:
        assert run_dir is not None and idx_path is not None
        if args.reference:
            build_reference(run_dir / "reference")
        if args.pilot:
            try:
                run_local_pilot(run_dir)
            except FileExistsError as exc:
                raise SystemExit(str(exc)) from exc
        if (run_dir / "local" / "turns.jsonl").is_file():
            write_local_analysis(run_dir / "local", run_root=run_dir)
        write_blind_html(run_dir)
        write_next_protocol(run_dir)
        index = build_index(run_dir)
        print(f"PF4 index: {idx_path} status={index.get('status')}", flush=True)
    if args.build_only:
        return 0
    if idx_path is not None and not idx_path.is_file():
        raise SystemExit(f"Нет index.json: {idx_path}")
    local_v11 = args.local_v11
    if local_v11 is None and not rebuild and args.run is None and args.scene is None:
        local_v11 = ROOT / "runs" / "pf150-current" / "local-v11"
    return launch_case(idx_path, scene_path=args.scene, headless=args.headless,
                       capture_dir=args.capture_dir, resolution=args.resolution, perf_out=args.perf_out,
                       local_v11=local_v11, story_save=args.story_save,
                       pf5_chapter=(args.chapter or "S01") if use_pf5 else None,
                       pf5_save=args.pf5_save)


def cmd_verify_case(args) -> int:
    from psyforge.pf4.paths import default_run_dir

    run_dir = (args.run or default_run_dir()).resolve()
    if not (run_dir / "index.json").is_file():
        raise SystemExit(f"Нет index.json: {run_dir}")
    py = sys.executable
    steps = [
        [py, str(ROOT / "tools" / "pf45_smoke.py"), "--run", str(run_dir)],
        [py, "-m", "unittest", "discover", "-s", "PF4", "-q"],
        [py, "-m", "unittest", "discover", "-s", "tests/pf4", "-q"],
    ]
    for cmd in steps:
        if subprocess.run(cmd, cwd=ROOT).returncode != 0:
            return 1
    print("PF4 CASE OK")
    return 0


def cmd_compare(args) -> int:
    import json
    from psyforge.compare.bundle import latest_bundle_dir, write_bundle
    from psyforge.godot import launch_compare

    bundle_dir = Path(args.out) if args.out else latest_bundle_dir()
    compare_path = write_bundle(bundle_dir)
    print(f"compare bundle: {compare_path}")
    if args.build_only:
        return 0
    return launch_compare(compare_path, headless=args.headless)


def cmd_show(args) -> int:
    from psyforge.godot import launch_viewer

    directory = Path(args.directory) if args.directory else _latest_run()
    session = directory / "session.json"
    if not session.is_file():
        raise SystemExit(f"Нет {session}")
    spatial = directory / "spatial.json"
    print(f"Просмотр: {directory} (viewer=white)")
    return launch_viewer(
        session,
        viewer="white",
        spatial_path=spatial if spatial.is_file() else None,
    )


ROOT = Path(__file__).resolve().parents[1]


def _latest_run() -> Path:
    runs = ROOT / "runs"
    if not runs.is_dir():
        return runs / "demo42"
    candidates = sorted(
        (p for p in runs.iterdir() if p.is_dir() and (p / "session.json").is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if candidates:
        return candidates[0]
    demo = runs / "demo42"
    if (demo / "session.json").is_file():
        return demo
    raise SystemExit("Нет записей в runs/. Сначала: python -m psyforge run --profile mock ...")


async def cmd_batch(args) -> int:
    if args.profile != "mock":
        raise SystemExit("batch в MVP только с --profile mock")
    base = Path(args.out)
    base.mkdir(parents=True, exist_ok=True)
    pairs: list[Pair] = []
    dirs: list[str] = []
    for i in range(args.count):
        seed = args.seed + i
        run_dir = base / f"quiet-{seed}"
        config = build_config("mock")
        pair = await run_to_directory(config, seed, run_dir, probe_local=False)
        pairs.append(pair)
        dirs.append(str(run_dir))
    summary = study.summarize(tuple(pairs))
    (base / "summary.json").write_text(
        __import__("json").dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Серия {args.count} в {base}, delta_pp={summary['delta_pp']}")
    print("Просмотр: python -m psyforge replay " + dirs[0] + " --view")
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="psyforge")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run")
    run_p.add_argument("--profile", choices=["mock", "local", "cloud"], default="mock")
    run_p.add_argument("--seed", type=int, default=42)
    run_p.add_argument("--out", required=True)
    run_p.add_argument("--routes")
    run_p.add_argument("--allow-cloud", action="store_true")
    run_p.add_argument("--max-requests", type=int)
    run_p.add_argument("--view", action="store_true")
    run_p.add_argument("--viewer", choices=["classic", "white"], default="white")
    run_p.add_argument("--scenario", default="quiet")
    run_p.add_argument("--spatial")

    rep = sub.add_parser("replay")
    rep.add_argument("directory")
    rep.add_argument("--view", action="store_true")
    rep.add_argument("--viewer", choices=["classic", "white"], default="white")
    rep.add_argument("--spatial")

    sub.add_parser("studio")

    show_p = sub.add_parser("show")
    show_p.add_argument("directory", nargs="?")

    sub.add_parser("verify")

    bat = sub.add_parser("batch")
    bat.add_argument("--profile", choices=["mock"], default="mock")
    bat.add_argument("--seed", type=int, required=True)
    bat.add_argument("--count", type=int, default=10)
    bat.add_argument("--out", required=True)

    lab = sub.add_parser("lab")
    lab.add_argument("--scenario", default="objects-study")
    lab.add_argument("--profile", choices=["mock"], default="mock")
    lab.add_argument("--plan")
    lab.add_argument("--out", required=True)

    cmp = sub.add_parser("compare")
    cmp.add_argument("--out")
    cmp.add_argument("--build-only", action="store_true")
    cmp.add_argument("--headless", action="store_true")

    case = sub.add_parser("case")
    case.add_argument("--case-id", choices=("P-01-LAB", "R-01", "PF150"),
                      help="bare case → PF6 player; P-01-LAB+--chapter → PF5 workshop; R-01 → Roman")
    case.add_argument("--chapter", choices=("S01", "S02", "S03", "S04", "S05", "S06"),
                      help="open PF5 workshop chapter (not the PF6 player)")
    case.add_argument("--pf6-out", type=Path, default=None,
                      help="PF6 OUT directory (default runs/pf6-first)")
    case.add_argument("--pf5-save", type=Path, help="separate directory for PF5 workshop saves")
    case.add_argument("--run", type=Path, help="RUN directory")
    case.add_argument("--run-id", help="create RUN id")
    case.add_argument("--init", action="store_true")
    case.add_argument("--reference", action="store_true", help="build REF series into RUN/reference")
    case.add_argument("--pilot", action="store_true", help="run LOCAL Ollama pilot (once)")
    case.add_argument("--scene", type=Path)
    case.add_argument("--build-only", action="store_true")
    case.add_argument("--headless", action="store_true")
    case.add_argument("--resolution", help="Godot window size, e.g. 1152x720")
    case.add_argument("--capture-dir", type=Path, help="capture the displayed case lab and exit")
    case.add_argument("--perf-out", type=Path, help="measure 30 seconds of displayed frames and exit")
    case.add_argument("--local-v11", type=Path, help="open a PF150 LOCAL-v1.1 recording without writing to it")
    case.add_argument("--story-save", type=Path, help="separate directory for the simulator's saved branches")

    vc = sub.add_parser("verify-case")
    vc.add_argument("--run", type=Path)

    args = parser.parse_args(argv)
    if args.cmd == "run":
        return asyncio.run(cmd_run(args))
    if args.cmd == "replay":
        return cmd_replay(args)
    if args.cmd == "batch":
        return asyncio.run(cmd_batch(args))
    if args.cmd == "studio":
        return cmd_studio(args)
    if args.cmd == "show":
        return cmd_show(args)
    if args.cmd == "verify":
        return cmd_verify()
    if args.cmd == "lab":
        return asyncio.run(cmd_lab(args))
    if args.cmd == "compare":
        return cmd_compare(args)
    if args.cmd == "case":
        return cmd_case(args)
    if args.cmd == "verify-case":
        return cmd_verify_case(args)
    return 1


def cmd_verify() -> int:
    import subprocess

    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "pf2-full-check.sh"
    if not script.is_file():
        raise SystemExit(f"Нет {script}")
    proc = subprocess.run(["bash", str(script)], cwd=root)
    return int(proc.returncode)


if __name__ == "__main__":
    raise SystemExit(main())