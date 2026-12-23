"""Objects scenario: dialogue + spatial reducer in one loop."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from pfkit.contracts import Case, Failure, ORDER, Pair, Record, Reply, Route

from psyforge import roles, world
from psyforge.config import AppConfig, route_for_actor
from psyforge.spatial.models import SpatialCommand, SpatialTurn
from psyforge.spatial.parse import parse_spatial_turn_json
from psyforge.spatial.prompts import build as build_spatial_prompt
from psyforge.spatial.prompts import schema_retry_suffix
from psyforge.spatial.reducer import initial_objects, reduce_step
from psyforge.spatial.state import RecordObject, default_floor_zones, is_sitting
from psyforge.spatial_export import _figure_xz, _mock_spatial_command
from psyforge.spatial_align import align_decision
from psyforge.spatial_observe import noop_command, observe_spatial

from psyforge.app import CallMeta, RunState, _fallback_decision


@dataclass
class SpatialRunMeta:
    spatial_sources: list[str] = field(default_factory=list)
    spatial_errors: list[str | None] = field(default_factory=list)


async def _maybe_boost_spatial_cmd(
    route,
    sview,
    turn: SpatialTurn,
    reply: Reply,
    *,
    config: AppConfig,
    state: RunState,
    attempts_cap: int,
) -> SpatialTurn:
    """One extra Ollama call when dialogue parsed but spatial op stayed noop while take/put allowed."""
    extra = set(sview.allowed_ops) - {"noop"}
    if turn.cmd.op != "noop" or not extra or route.backend != "ollama":
        return turn
    if state.http_spent >= config.budget_per_pair:
        return turn
    from pfkit.contracts import Prompt

    hint = (
        "Повтор: оставь те же action, line, mood, dx, dz, yaw. "
        f"Измени только op/object_id/target. Разрешённые op: {list(sview.allowed_ops)}. "
        "Если куб свободен и ты «Я» на шаге взятия — верни take. Если держишь куб — put в зону Z."
    )
    prompt = build_spatial_prompt(sview)
    prompt = Prompt(system=prompt.system, user=prompt.user + "\n\n" + hint)
    try:
        turn2, reply2 = await _request_spatial_turn(
            route,
            sview,
            allow_cloud=config.allow_cloud,
            max_attempts=1,
            prompt_override=prompt,
        )
    except Failure:
        return turn
    state.http_spent += reply2.attempts
    if turn2.cmd.op == "noop":
        return turn
    return SpatialTurn(decision=turn.decision, cmd=turn2.cmd)


async def _request_spatial_turn(
    route: Route,
    view,
    *,
    allow_cloud: bool,
    max_attempts: int,
    prompt_override=None,
) -> tuple[SpatialTurn, Reply]:
    from psyforge.providers import request_spatial_turn

    prompt = prompt_override or build_spatial_prompt(view)
    return await request_spatial_turn(
        route,
        prompt,
        allow_cloud=allow_cloud,
        max_attempts=max_attempts,
        parse_turn=parse_spatial_turn_json,
        retry_suffix=schema_retry_suffix(),
    )


def _mock_turn(
    case: Case,
    branch: str,
    past: tuple[Record, ...],
    seed: int,
    *,
    study: bool = False,
) -> SpatialTurn:
    wv = world.observe(case, branch, past)  # type: ignore[arg-type]
    decision = roles.mock(wv)
    if study:
        from psyforge.spatial_export import _mock_spatial_command_study

        cmd = _mock_spatial_command_study(wv.tick, wv.actor, seed)
    else:
        mock_seed = seed if branch == "A" else seed + 1
        cmd = _mock_spatial_command(wv.tick, wv.actor, mock_seed)
    return SpatialTurn(decision=decision, cmd=cmd)


def _clamp_cmd_for_actor(actor: str, cmd: SpatialCommand) -> SpatialCommand:
    if is_sitting(actor):
        return noop_command()
    return cmd


async def run_branch_objects(
    config: AppConfig,
    case: Case,
    branch: str,
    state: RunState,
    *,
    seed: int,
    spatial_meta: SpatialRunMeta,
    study: bool = False,
) -> tuple[tuple[Record, ...], tuple[SpatialCommand, ...]]:
    past: list[Record] = list(world.opening(case, branch))  # type: ignore[arg-type]
    objects: tuple[RecordObject, ...] = initial_objects()
    commands: list[SpatialCommand] = []

    for tick in range(2):
        cmd = noop_command()
        commands.append(cmd)
        rec = past[tick]
        step = reduce_step(
            objects,
            tick=tick,
            actor=ORDER[tick],
            command=cmd,
            figure_xz=_figure_xz(rec),
        )
        objects = step.objects

    while len(past) < 10:
        sview = observe_spatial(case, branch, tuple(past), objects)
        route = route_for_actor(config, sview.actor)
        flags: tuple[str, ...] = ()
        if route.backend == "mock":
            turn = _mock_turn(case, branch, tuple(past), seed, study=study)
            source = "mock"
            meta = CallMeta(
                branch=branch,
                tick=sview.tick,
                source="mock",
                attempts=0,
                elapsed_ms=0,
                input_tokens=None,
                output_tokens=None,
            )
        else:
            attempts_cap = 2
            if config.max_requests is not None:
                remaining = config.max_requests - state.http_spent
                if remaining <= 0:
                    raise Failure("budget", 0)
                attempts_cap = min(2, remaining)
            else:
                remaining_pair = config.budget_per_pair - state.http_spent
                if remaining_pair <= 0:
                    raise Failure("budget", 0)
                attempts_cap = min(2, remaining_pair)
            try:
                turn, reply = await _request_spatial_turn(
                    route,
                    sview,
                    allow_cloud=config.allow_cloud,
                    max_attempts=attempts_cap,
                )
                import os

                if os.environ.get("PF3_DECISION_MODE", "assisted") != "natural":
                    turn = await _maybe_boost_spatial_cmd(
                        route,
                        sview,
                        turn,
                        reply,
                        config=config,
                        state=state,
                        attempts_cap=attempts_cap,
                    )
                state.http_spent += reply.attempts
                source = route.backend
                meta = CallMeta(
                    branch=branch,
                    tick=sview.tick,
                    source=source,
                    attempts=reply.attempts,
                    elapsed_ms=reply.elapsed_ms,
                    input_tokens=reply.input_tokens,
                    output_tokens=reply.output_tokens,
                )
            except Failure as exc:
                state.http_spent += exc.attempts
                if exc.code in {"config", "auth", "model_missing", "cloud_denied", "budget"}:
                    raise
                turn = SpatialTurn(decision=_fallback_decision(), cmd=noop_command())
                source = "fallback"
                flags = (exc.code,)
                meta = CallMeta(
                    branch=branch,
                    tick=sview.tick,
                    source=source,
                    attempts=exc.attempts,
                    elapsed_ms=0,
                    input_tokens=None,
                    output_tokens=None,
                    error=exc.code,
                )

        cmd = _clamp_cmd_for_actor(sview.actor, turn.cmd)
        wview = world.observe(case, branch, tuple(past))  # type: ignore[arg-type]
        decision = align_decision(case, branch, tuple(past), wview, turn.decision)
        rec = world.apply(case, branch, tuple(past), decision, source, flags)
        step = reduce_step(
            objects,
            tick=rec.public.tick,
            actor=rec.public.actor,
            command=cmd,
            figure_xz=_figure_xz(rec),
        )
        commands.append(cmd)
        spatial_meta.spatial_sources.append(source)
        spatial_meta.spatial_errors.append(
            None if step.snapshot.result.accepted else step.snapshot.result.code
        )
        objects = step.objects
        past.append(rec)
        state.calls.append(meta)

    return tuple(past), tuple(commands)


async def simulate_pair_objects(
    config: AppConfig,
    seed: int,
    *,
    probe_local: bool = True,
    scenario: str = "objects",
) -> tuple[Pair, list[CallMeta], tuple[tuple[SpatialCommand, ...], tuple[SpatialCommand, ...]], SpatialRunMeta]:
    if config.profile == "local" and probe_local:
        from psyforge.providers import probe_ollama_model

        model = config.local_model
        ok = await probe_ollama_model(model)
        if not ok:
            raise SystemExit(f"Локальная модель недоступна на 127.0.0.1:11434: {model}")

    study = scenario in ("objects-study", "objects-study-v1")
    case = world.make_case(seed)
    state = RunState()
    meta = SpatialRunMeta()
    a_stream, a_cmds = await run_branch_objects(
        config, case, "A", state, seed=seed, spatial_meta=meta, study=study
    )
    b_stream, b_cmds = await run_branch_objects(
        config, case, "B", state, seed=seed, spatial_meta=meta, study=study
    )
    pair = Pair(case=case, a=a_stream, b=b_stream)
    return pair, state.calls, (a_cmds, b_cmds), meta


__all__ = ["simulate_pair_objects", "SpatialRunMeta", "run_branch_objects"]