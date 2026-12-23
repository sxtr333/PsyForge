"""Build SpatialView from v1 world timeline and reducer object state."""
from __future__ import annotations

from pfkit.contracts import Case, NAMES, ORDER, Public, Record

from psyforge import world
from psyforge.spatial.models import FigurePose, FloorZone, HistoryLine, ObjectId, SceneObject, SpatialOp, SpatialView
from psyforge.spatial.state import RecordObject, default_floor_zones, is_sitting


def _scene_objects(objects: tuple[RecordObject, ...]) -> tuple[SceneObject, ...]:
    return tuple(
        SceneObject(
            id=o.id,
            kind=o.kind,
            x=o.xyz[0],
            z=o.xyz[2],
            yaw=o.yaw_deg,
            held_by=o.held_by,
        )
        for o in objects
    )


def holding_for_actor(objects: tuple[RecordObject, ...], actor: str) -> ObjectId | None:
    for obj in objects:
        if obj.held_by == actor:
            return obj.id
    return None


def allowed_ops(
    actor: str,
    *,
    holding: ObjectId | None,
) -> tuple[SpatialOp, ...]:
    if is_sitting(actor):
        return ("noop",)
    ops: list[SpatialOp] = ["noop", "move"]
    if holding is None:
        ops.append("take")
    else:
        ops.append("put")
    return tuple(ops)


def _history_from_past(past: tuple[Record, ...]) -> tuple[HistoryLine, ...]:
    rows: list[HistoryLine] = []
    for rec in past:
        pub: Public = rec.public
        rows.append(
            HistoryLine(
                tick=pub.tick,
                speaker=NAMES[pub.actor],
                action=pub.action,
                line=pub.line,
            )
        )
    return tuple(rows)


def observe_spatial(
    case: Case,
    branch: str,
    past: tuple[Record, ...],
    objects: tuple[RecordObject, ...],
) -> SpatialView:
    view = world.observe(case, branch, past)  # type: ignore[arg-type]
    poses = past[-1].public.poses if past else case.start
    figures = (
        FigurePose(id="mother", x=poses[0].x, z=poses[0].z, yaw=poses[0].yaw, mood=poses[0].mood),
        FigurePose(id="self", x=poses[1].x, z=poses[1].z, yaw=poses[1].yaw, mood=poses[1].mood),
        FigurePose(id="brother", x=poses[2].x, z=poses[2].z, yaw=poses[2].yaw, mood=poses[2].mood),
    )
    hold = holding_for_actor(objects, view.actor)
    zones: tuple[FloorZone, ...] = default_floor_zones()
    return SpatialView(
        tick=view.tick,
        actor=view.actor,
        allowed_ops=allowed_ops(view.actor, holding=hold),
        figures=figures,
        objects=_scene_objects(objects),
        zones=zones,
        history=_history_from_past(past),
        memory=view.memory,
        holding=hold,
    )


def noop_command():
    from psyforge.spatial.models import SpatialCommand

    return SpatialCommand(op="noop", object_id=None, target=None)


def actor_for_tick(tick: int) -> str:
    return ORDER[tick]


__all__ = [
    "allowed_ops",
    "actor_for_tick",
    "holding_for_actor",
    "noop_command",
    "observe_spatial",
]