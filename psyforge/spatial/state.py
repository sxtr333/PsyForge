"""Public spatial.json frame types (reducer output)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pfkit.contracts import Actor

from .models import ObjectId, SpatialOp

SpatialActor = Actor


class _Frame(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, strict=True)


class RecordObject(_Frame):
    id: ObjectId
    kind: Literal["cube", "cylinder"]
    xyz: tuple[float, float, float]
    yaw_deg: float
    held_by: Literal["mother", "self", "brother"] | None


class SpatialAction(_Frame):
    op: SpatialOp
    object_id: ObjectId | None
    target: tuple[float, float] | None


class SpatialResult(_Frame):
    accepted: bool
    code: str = Field(min_length=1, max_length=64)


class SpatialSnapshot(_Frame):
    tick: int = Field(ge=0)
    actor: SpatialActor
    objects: tuple[RecordObject, ...]
    action: SpatialAction
    result: SpatialResult
    path: tuple[tuple[float, float], ...] = ()

    @field_validator("path")
    @classmethod
    def finite_path(
        cls, v: tuple[tuple[float, float], ...]
    ) -> tuple[tuple[float, float], ...]:
        out: list[tuple[float, float]] = []
        for pair in v:
            x, z = pair
            if not (math.isfinite(x) and math.isfinite(z)):
                raise ValueError("path must be finite")
            out.append((float(x), float(z)))
        return tuple(out)


class StepOutcome(_Frame):
    objects: tuple[RecordObject, ...]
    snapshot: SpatialSnapshot
    walk_target: tuple[float, float] | None = None


PUT_ZONE_RADIUS = 0.9


def zone_contains(floor_zones: tuple, x: float, z: float) -> bool:
    import math as m

    for zone in floor_zones:
        if m.hypot(x - zone.x, z - zone.z) <= PUT_ZONE_RADIUS:
            return True
    return False


def default_floor_zones():
    from .models import FloorZone

    return (
        FloorZone(id="zone_a", x=-1.2, z=-0.8),
        FloorZone(id="zone_b", x=1.2, z=-0.8),
    )


_STANDING = frozenset({"mother", "self", "brother"})
_SITTING = frozenset({"client", "psych"})


def is_standing(actor: SpatialActor) -> bool:
    return actor in _STANDING


def is_sitting(actor: SpatialActor) -> bool:
    return actor in _SITTING


CLIENT_XZ = (-3.72, 2.20)
PSYCH_XZ = (3.72, 2.20)