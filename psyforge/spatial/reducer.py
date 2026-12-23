"""Apply one spatial command to object state."""

from __future__ import annotations

import copy
import math
from typing import Sequence

from psyforge.spatial.geometry import (
    RAD,
    WALK_SPEED,
    approach_put,
    approach_take,
    figure_positions,
    path_length,
    path_to,
)
from psyforge.spatial.models import FloorZone, ObjectId, SceneObject, SpatialCommand, SpatialOp
from psyforge.spatial.state import (
    CLIENT_XZ,
    PSYCH_XZ,
    RecordObject,
    SpatialAction,
    SpatialActor,
    SpatialResult,
    SpatialSnapshot,
    StepOutcome,
    default_floor_zones,
    is_sitting,
    zone_contains,
)

_Y_DEFAULT = 0.224
WALK_PHASE_SEC = 3.8


def _scene_to_record(obj: SceneObject) -> RecordObject:
    return RecordObject(
        id=obj.id,
        kind=obj.kind,
        xyz=(obj.x, _Y_DEFAULT, obj.z),
        yaw_deg=obj.yaw,
        held_by=obj.held_by,
    )


def _record_to_scene(obj: RecordObject) -> SceneObject:
    return SceneObject(
        id=obj.id,
        kind=obj.kind,
        x=obj.xyz[0],
        z=obj.xyz[2],
        yaw=obj.yaw_deg,
        held_by=obj.held_by,
    )


def initial_objects() -> tuple[RecordObject, ...]:
    return (
        _scene_to_record(
            SceneObject(
                id="cube", kind="cube", x=0.80, z=0.98, yaw=0.0, held_by=None
            )
        ),
        _scene_to_record(
            SceneObject(
                id="cylinder",
                kind="cylinder",
                x=-1.45,
                z=-1.61,
                yaw=0.0,
                held_by=None,
            )
        ),
    )


def _actor_index(actor: SpatialActor, standing_roles: tuple[SpatialActor, ...]) -> int | None:
    if is_sitting(actor):
        return None
    try:
        return standing_roles.index(actor)
    except ValueError:
        return None


def _selected_figure_idx(actor: SpatialActor, standing_roles: tuple[SpatialActor, ...]) -> int:
    idx = _actor_index(actor, standing_roles)
    return -1 if idx is None else idx


def _objects_xy(
    objects: Sequence[RecordObject], holding_idx: int | None
) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for i, obj in enumerate(objects):
        if holding_idx is not None and i == holding_idx:
            out.append((float("nan"), float("nan")))
        else:
            out.append((obj.xyz[0], obj.xyz[2]))
    return out


def _holding_idx(objects: Sequence[RecordObject], actor: SpatialActor) -> int | None:
    for i, obj in enumerate(objects):
        if obj.held_by == actor:
            return i
    return None


def _object_idx(objects: Sequence[RecordObject], object_id: ObjectId) -> int | None:
    for i, obj in enumerate(objects):
        if obj.id == object_id:
            return i
    return None


def _max_walk(origin: tuple[float, float], dt: float) -> float:
    return WALK_SPEED * min(dt, WALK_PHASE_SEC) * 0.98


def _reject(
    *,
    tick: int,
    actor: SpatialActor,
    objects: tuple[RecordObject, ...],
    code: str,
) -> StepOutcome:
    snap = SpatialSnapshot(
        tick=tick,
        actor=actor,
        objects=objects,
        action=SpatialAction(op="noop", object_id=None, target=None),
        result=SpatialResult(accepted=False, code=code),
        path=(),
    )
    return StepOutcome(objects=objects, snapshot=snap, walk_target=None)


def _accept(
    *,
    tick: int,
    actor: SpatialActor,
    objects: tuple[RecordObject, ...],
    op: SpatialOp,
    object_id: ObjectId | None,
    target: tuple[float, float] | None,
    path: tuple[tuple[float, float], ...],
    code: str = "ok",
    walk_target: tuple[float, float] | None = None,
) -> StepOutcome:
    snap = SpatialSnapshot(
        tick=tick,
        actor=actor,
        objects=objects,
        action=SpatialAction(op=op, object_id=object_id, target=target),
        result=SpatialResult(accepted=True, code=code),
        path=path,
    )
    return StepOutcome(objects=objects, snapshot=snap, walk_target=walk_target)


def _attach_to_actor(
    obj: RecordObject, actor_xz: tuple[float, float], yaw_deg: float
) -> RecordObject:
    ax, az = actor_xz
    yaw_r = math.radians(yaw_deg)
    return obj.model_copy(
        update={
            "xyz": (ax + math.sin(yaw_r) * RAD, 0.974, az + math.cos(yaw_r) * RAD),
            "yaw_deg": yaw_deg,
        }
    )


def reduce_step(
    objects: tuple[RecordObject, ...],
    *,
    tick: int,
    actor: SpatialActor,
    command: SpatialCommand,
    figure_xz: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    standing_roles: tuple[SpatialActor, SpatialActor, SpatialActor] = (
        "mother",
        "self",
        "brother",
    ),
    zones: tuple[FloorZone, ...] | None = None,
    dt: float = 5.0,
) -> StepOutcome:
    """Single-tick reducer; rejection leaves ``objects`` unchanged."""
    prior = objects
    if not math.isfinite(dt) or dt <= 0:
        return _reject(tick=tick, actor=actor, objects=prior, code="bad_dt")

    zone_list = zones if zones is not None else default_floor_zones()
    fig_idx = _actor_index(actor, standing_roles)
    selected = _selected_figure_idx(actor, standing_roles)
    figures = figure_positions(
        figure_xz, client_xz=CLIENT_XZ, psych_xz=PSYCH_XZ
    )

    if command.op != "noop" and is_sitting(actor):
        return _reject(tick=tick, actor=actor, objects=prior, code="sitting_only_noop")

    if command.op == "noop":
        return _accept(
            tick=tick,
            actor=actor,
            objects=prior,
            op="noop",
            object_id=None,
            target=None,
            path=(),
        )

    if fig_idx is None or selected < 0:
        return _reject(tick=tick, actor=actor, objects=prior, code="unknown_actor")

    origin = figure_xz[fig_idx]
    holding_idx = _holding_idx(prior, actor)
    carrying = holding_idx is not None
    obj_xy = _objects_xy(prior, holding_idx)

    if command.op == "move":
        assert command.target is not None
        trail = path_to(
            origin,
            command.target,
            selected=selected,
            figures=figures,
            object_xz=obj_xy,
            holding_idx=holding_idx,
            carrying=carrying,
        )
        if not trail:
            return _reject(tick=tick, actor=actor, objects=prior, code="path_blocked")
        if path_length(trail, origin) > _max_walk(origin, dt) + 1e-6:
            return _reject(tick=tick, actor=actor, objects=prior, code="path_too_long")

        new_objects = list(prior)
        if holding_idx is not None:
            end = trail[-1]
            new_objects[holding_idx] = _attach_to_actor(
                new_objects[holding_idx], end, new_objects[holding_idx].yaw_deg
            )
        return _accept(
            tick=tick,
            actor=actor,
            objects=tuple(new_objects),
            op="move",
            object_id=None,
            target=command.target,
            path=tuple(trail),
            walk_target=trail[-1],
        )

    if command.op == "take":
        assert command.object_id is not None
        oidx = _object_idx(prior, command.object_id)
        if oidx is None:
            return _reject(tick=tick, actor=actor, objects=prior, code="unknown_object")
        obj = prior[oidx]
        if obj.held_by is not None:
            return _reject(tick=tick, actor=actor, objects=prior, code="already_held")
        if _holding_idx(prior, actor) is not None:
            return _reject(tick=tick, actor=actor, objects=prior, code="hands_full")

        dest = (obj.xyz[0], obj.xyz[2])
        approach = approach_take(
            origin,
            dest,
            selected=selected,
            figures=figures,
            object_xz=obj_xy,
            obj_idx=oidx,
        )
        if approach is None:
            return _reject(tick=tick, actor=actor, objects=prior, code="path_blocked")
        trail, facing = approach
        facing_deg = math.degrees(facing)
        if path_length(trail, origin) > _max_walk(origin, dt) + 1e-6:
            return _reject(tick=tick, actor=actor, objects=prior, code="path_too_long")

        updated = _attach_to_actor(
            obj.model_copy(update={"held_by": actor, "yaw_deg": facing_deg}),
            trail[-1],
            facing_deg,
        )
        new_objects = list(prior)
        new_objects[oidx] = updated
        return _accept(
            tick=tick,
            actor=actor,
            objects=tuple(new_objects),
            op="take",
            object_id=command.object_id,
            target=None,
            path=tuple(trail),
            walk_target=trail[-1],
        )

    if command.op == "put":
        assert command.object_id is not None and command.target is not None
        oidx = _object_idx(prior, command.object_id)
        if oidx is None:
            return _reject(tick=tick, actor=actor, objects=prior, code="unknown_object")
        obj = prior[oidx]
        if obj.held_by != actor:
            return _reject(tick=tick, actor=actor, objects=prior, code="not_holding")

        tx, tz = command.target
        if not zone_contains(zone_list, tx, tz):
            return _reject(tick=tick, actor=actor, objects=prior, code="zone_not_allowed")

        if blocked_goal_occupied(
            (tx, tz), figures, selected, oidx, obj_xy
        ):
            return _reject(tick=tick, actor=actor, objects=prior, code="target_occupied")

        trail = approach_put(
            origin,
            (tx, tz),
            selected=selected,
            figures=figures,
            object_xz=obj_xy,
            holding_idx=oidx,
        )
        if not trail:
            return _reject(tick=tick, actor=actor, objects=prior, code="path_blocked")
        if path_length(trail, origin) > _max_walk(origin, dt) + 1e-6:
            return _reject(tick=tick, actor=actor, objects=prior, code="path_too_long")

        placed = obj.model_copy(
            update={
                "held_by": None,
                "xyz": (tx, _Y_DEFAULT, tz),
            }
        )
        new_objects = list(prior)
        new_objects[oidx] = placed
        return _accept(
            tick=tick,
            actor=actor,
            objects=tuple(new_objects),
            op="put",
            object_id=command.object_id,
            target=command.target,
            path=tuple(trail),
            walk_target=trail[-1],
        )

    return _reject(tick=tick, actor=actor, objects=prior, code="invalid_op")


def blocked_goal_occupied(
    end: tuple[float, float],
    figures: Sequence[tuple[float, float]],
    selected: int,
    holding_idx: int,
    obj_xy: Sequence[tuple[float, float]],
) -> bool:
    from psyforge.spatial.geometry import blocked

    if blocked(
        end[0],
        end[1],
        selected=selected,
        figures=figures,
        object_xz=obj_xy,
        holding_idx=holding_idx,
        carrying=False,
        skip_obj=holding_idx,
    ):
        return True
    for j, (ox, oz) in enumerate(obj_xy):
        if j == holding_idx:
            continue
        if math.hypot(end[0] - ox, end[1] - oz) < 0.45:
            return True
    return False


def replay_objects(
    initial: tuple[RecordObject, ...],
    steps: Sequence[
        tuple[SpatialActor, SpatialCommand, tuple[tuple[float, float], ...]]
    ],
    *,
    tick_start: int = 0,
    zones: tuple[FloorZone, ...] | None = None,
) -> tuple[RecordObject, ...]:
    state = initial
    tick = tick_start
    for actor, cmd, poses in steps:
        out = reduce_step(
            state,
            tick=tick,
            actor=actor,
            command=cmd,
            figure_xz=poses,
            zones=zones,
        )
        if out.snapshot.result.accepted:
            state = out.objects
        tick += 1
    return state


def branch_state_copy(
    objects: tuple[RecordObject, ...],
) -> tuple[RecordObject, ...]:
    return tuple(copy.deepcopy(o) for o in objects)


def scene_objects(objects: Sequence[RecordObject]) -> tuple[SceneObject, ...]:
    return tuple(_record_to_scene(o) for o in objects)