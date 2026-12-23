"""v2 spatial types (prompt + model JSON only; reducer lives here later)."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from pfkit.contracts import Actor, Decision, Mood, Short

SpatialOp = Literal["noop", "move", "take", "put"]
ObjectId = Literal["cube", "cylinder"]
ZoneId = Literal["zone_a", "zone_b"]

_JsonShort = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]


class _SpatialData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, strict=True)


class FigurePose(_SpatialData):
    id: Literal["mother", "self", "brother"]
    x: float
    z: float
    yaw: float
    mood: Mood


class SceneObject(_SpatialData):
    id: ObjectId
    kind: Literal["cube", "cylinder"]
    x: float
    z: float
    yaw: float
    held_by: Literal["mother", "self", "brother"] | None


class FloorZone(_SpatialData):
    id: ZoneId
    x: float
    z: float


class HistoryLine(_SpatialData):
    tick: int = Field(ge=0, le=9)
    speaker: _JsonShort
    action: Literal["say", "ask", "offer", "disclose", "accept", "reject", "pass"]
    line: Short


class SpatialView(_SpatialData):
    """Observation visible to one actor in branch A or B (no other branch)."""

    tick: int = Field(ge=2, le=9)
    actor: Actor
    allowed_ops: tuple[SpatialOp, ...] = Field(min_length=1)
    figures: tuple[FigurePose, FigurePose, FigurePose]
    objects: tuple[SceneObject, ...]
    zones: tuple[FloorZone, ...]
    history: tuple[HistoryLine, ...]
    memory: tuple[Short, ...] = ()
    holding: ObjectId | None = None


class SpatialCommand(_SpatialData):
    op: SpatialOp
    object_id: ObjectId | None
    target: tuple[float, float] | None

    @model_validator(mode="after")
    def coherent(self) -> SpatialCommand:
        if self.op == "noop":
            if self.object_id is not None or self.target is not None:
                raise ValueError("noop expects null ids")
        elif self.op == "move":
            if self.object_id is not None or self.target is None:
                raise ValueError("move needs target [x,z]")
        elif self.op == "take":
            if self.object_id is None or self.target is not None:
                raise ValueError("take needs object_id")
        elif self.op == "put":
            if self.object_id is None or self.target is None:
                raise ValueError("put needs object_id and target")
        if self.target is not None:
            x, z = self.target
            if not (-3.0 <= x <= 3.0 and -2.0 <= z <= 1.5):
                raise ValueError("target out of room")
        return self


class SpatialTurn(_SpatialData):
    """One model reply: dialogue Decision plus compact spatial command."""

    decision: Decision
    cmd: SpatialCommand


__all__ = [
    "FigurePose",
    "FloorZone",
    "HistoryLine",
    "ObjectId",
    "SceneObject",
    "SpatialCommand",
    "SpatialOp",
    "SpatialTurn",
    "SpatialView",
    "ZoneId",
]