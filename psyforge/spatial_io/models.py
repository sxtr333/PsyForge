"""Pydantic models for spatial.json v2 (public export only)."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pfkit.contracts import ORDER, Actor

SpatialOp = Literal["noop", "move", "take", "put"]
ObjectKind = Literal["cube", "cylinder"]
SpatialVersion = Literal[2]
Units = Literal["m"]
FigureHolder = Literal["mother", "self", "brother"]

_XZ = Annotated[list[float], Field(min_length=2, max_length=2)]
_XYZ = Annotated[list[float], Field(min_length=3, max_length=3)]


class _SpatialData(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        str_strip_whitespace=True,
        strict=True,
    )


class SpatialObject(_SpatialData):
    id: str = Field(min_length=1, max_length=32)
    kind: ObjectKind
    xyz: _XYZ
    yaw_deg: float = Field(ge=-180, le=180)
    held_by: FigureHolder | None = None


class SpatialAction(_SpatialData):
    op: SpatialOp
    object_id: str | None = None
    target: _XZ | None = None

    @model_validator(mode="after")
    def _op_fields(self) -> SpatialAction:
        if self.op == "noop":
            if self.object_id is not None or self.target is not None:
                raise ValueError("noop requires null object_id and target")
        elif self.op == "move":
            if self.target is None:
                raise ValueError("move requires target")
        elif self.op == "take":
            if self.object_id is None:
                raise ValueError("take requires object_id")
            if self.target is not None:
                raise ValueError("take forbids target")
        elif self.op == "put":
            if self.object_id is None or self.target is None:
                raise ValueError("put requires object_id and target")
        return self


class SpatialResult(_SpatialData):
    accepted: bool
    code: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _code_when_rejected(self) -> SpatialResult:
        if not self.accepted and (self.code is None or not self.code.strip()):
            raise ValueError("rejected result requires a non-empty code")
        return self


class SpatialSnapshot(_SpatialData):
    tick: int = Field(ge=0, le=9)
    actor: Actor
    objects: tuple[SpatialObject, ...]
    action: SpatialAction
    result: SpatialResult
    path: tuple[tuple[float, float], ...] = ()

    @field_validator("path", mode="before")
    @classmethod
    def _path_pairs(cls, value: Any) -> Any:
        if value is None:
            return ()
        out: list[tuple[float, float]] = []
        for point in value:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ValueError("path points must be [x, z]")
            out.append((float(point[0]), float(point[1])))
        return tuple(out)

    @model_validator(mode="after")
    def _rejected_is_noop(self) -> SpatialSnapshot:
        if not self.result.accepted and self.action.op != "noop":
            raise ValueError("rejected movement must export action op=noop")
        return self


class SpatialBranches(_SpatialData):
    A: tuple[SpatialSnapshot, ...] = Field(min_length=1)
    B: tuple[SpatialSnapshot, ...] = Field(min_length=1)


class SpatialDocument(_SpatialData):
    version: SpatialVersion
    scenario_id: str = Field(min_length=1, max_length=64)
    run_id: str = Field(min_length=1, max_length=128)
    session_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    units: Units
    branches: SpatialBranches


def expected_actor_for_tick(tick: int) -> Actor:
    if tick < 0 or tick > 9:
        raise ValueError("tick out of range")
    return ORDER[tick]


__all__ = [
    "FigureHolder",
    "ObjectKind",
    "SpatialAction",
    "SpatialBranches",
    "SpatialDocument",
    "SpatialObject",
    "SpatialOp",
    "SpatialResult",
    "SpatialSnapshot",
    "SpatialVersion",
    "expected_actor_for_tick",
]