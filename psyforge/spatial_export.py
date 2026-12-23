"""Build spatial.json v2 public documents from Pair runs."""
from __future__ import annotations

from pfkit.contracts import ORDER, Pair, Record

from psyforge.spatial.models import SpatialCommand
from psyforge.spatial.reducer import initial_objects, reduce_step
from psyforge.spatial.state import RecordObject, SpatialSnapshot as ReducerSnapshot
from psyforge.spatial_io.models import (
    SpatialAction,
    SpatialBranches,
    SpatialDocument,
    SpatialObject,
    SpatialResult,
    SpatialSnapshot,
)


def _figure_xz(rec: Record) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    poses = rec.public.poses
    return (
        (poses[0].x, poses[0].z),
        (poses[1].x, poses[1].z),
        (poses[2].x, poses[2].z),
    )


def _to_io_object(obj: RecordObject) -> SpatialObject:
    return SpatialObject(
        id=obj.id,
        kind=obj.kind,
        xyz=[obj.xyz[0], obj.xyz[1], obj.xyz[2]],
        yaw_deg=obj.yaw_deg,
        held_by=obj.held_by,
    )


def _to_io_snapshot(snap: ReducerSnapshot) -> SpatialSnapshot:
    code = None if snap.result.accepted else snap.result.code
    return SpatialSnapshot(
        tick=snap.tick,
        actor=snap.actor,
        objects=tuple(_to_io_object(o) for o in snap.objects),
        action=SpatialAction(
            op=snap.action.op,
            object_id=snap.action.object_id,
            target=list(snap.action.target) if snap.action.target is not None else None,
        ),
        result=SpatialResult(accepted=snap.result.accepted, code=code),
        path=snap.path,
    )


def _mock_spatial_command_study(tick: int, actor: str, seed: int) -> SpatialCommand:
    """objects-study-v1: both branches put cube in seed-specific shared floor zone."""
    if actor not in ("mother", "self", "brother"):
        return SpatialCommand(op="noop", object_id=None, target=None)
    from psyforge.lab.objects import make_objects_case

    case = make_objects_case(seed)
    from psyforge.spatial.state import default_floor_zones

    zone_id = case.shared_zone_ids[0]
    zone = next(z for z in default_floor_zones() if z.id == zone_id)
    if tick == 2 and actor == "self":
        return SpatialCommand(op="take", object_id="cube", target=None)
    if tick == 5 and actor == "self":
        return SpatialCommand(op="put", object_id="cube", target=(zone.x, zone.z))
    return SpatialCommand(op="noop", object_id=None, target=None)


def _mock_spatial_command(tick: int, actor: str, seed: int) -> SpatialCommand:
    """Deterministic demo ops aligned with SPEC table ticks 5/7/8 and floor zones."""
    if actor not in ("mother", "self", "brother"):
        return SpatialCommand(op="noop", object_id=None, target=None)
    from psyforge.spatial.state import default_floor_zones

    zone = default_floor_zones()[seed % 2]
    # «Я» ходит только на tick 2 и 5 (см. ORDER).
    if tick == 2 and actor == "self":
        return SpatialCommand(op="take", object_id="cube", target=None)
    if tick == 5 and actor == "self":
        return SpatialCommand(op="put", object_id="cube", target=(zone.x, zone.z))
    return SpatialCommand(op="noop", object_id=None, target=None)


def snapshots_for_branch(
    stream: tuple[Record, ...],
    *,
    enable_mock_ops: bool = False,
    seed: int = 0,
    commands: tuple[SpatialCommand, ...] | None = None,
) -> tuple[SpatialSnapshot, ...]:
    objects = initial_objects()
    out: list[SpatialSnapshot] = []
    for rec in stream:
        tick = rec.public.tick
        actor = ORDER[tick]
        if commands is not None:
            cmd = commands[tick]
        elif enable_mock_ops:
            cmd = _mock_spatial_command(tick, actor, seed)
        else:
            cmd = SpatialCommand(op="noop", object_id=None, target=None)
        step = reduce_step(
            objects,
            tick=tick,
            actor=actor,
            command=cmd,
            figure_xz=_figure_xz(rec),
        )
        out.append(_to_io_snapshot(step.snapshot))
        objects = step.objects
    return tuple(out)


def pair_to_spatial_document(
    pair: Pair,
    *,
    run_id: str,
    session_sha256: str,
    scenario_id: str = "shared-table",
    mock_spatial_ops: bool = False,
    branch_commands: tuple[tuple[SpatialCommand, ...], tuple[SpatialCommand, ...]] | None = None,
) -> SpatialDocument:
    seed = pair.case.seed
    ops = mock_spatial_ops or scenario_id == "shared-table"
    if branch_commands is not None:
        a_cmds, b_cmds = branch_commands
        a_snaps = snapshots_for_branch(pair.a, commands=a_cmds)
        b_snaps = snapshots_for_branch(pair.b, commands=b_cmds)
    else:
        a_snaps = snapshots_for_branch(pair.a, enable_mock_ops=ops, seed=seed)
        b_snaps = snapshots_for_branch(pair.b, enable_mock_ops=ops, seed=seed + 1)
    return SpatialDocument(
        version=2,
        scenario_id=scenario_id,
        run_id=run_id,
        session_sha256=session_sha256,
        units="m",
        branches=SpatialBranches(A=a_snaps, B=b_snaps),
    )


__all__ = ["pair_to_spatial_document", "snapshots_for_branch"]