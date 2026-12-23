"""Spatial v2: prompts, parsing, and deterministic world reducer."""

from __future__ import annotations

from .models import (
    FigurePose,
    FloorZone,
    HistoryLine,
    ObjectId,
    SceneObject,
    SpatialCommand,
    SpatialOp,
    SpatialTurn,
    SpatialView,
    ZoneId,
)
from .parse import parse_spatial_turn_json
from .prompts import PROMPT_VERSION, build, compact_observation, schema_retry_suffix
from .reducer import branch_state_copy, initial_objects, reduce_step, replay_objects, scene_objects
from .state import SpatialSnapshot, StepOutcome, default_floor_zones

__all__ = [
    "FigurePose",
    "FloorZone",
    "HistoryLine",
    "ObjectId",
    "PROMPT_VERSION",
    "SceneObject",
    "SpatialCommand",
    "SpatialOp",
    "SpatialSnapshot",
    "SpatialTurn",
    "SpatialView",
    "StepOutcome",
    "ZoneId",
    "branch_state_copy",
    "build",
    "compact_observation",
    "default_floor_zones",
    "initial_objects",
    "parse_spatial_turn_json",
    "reduce_step",
    "replay_objects",
    "scene_objects",
    "schema_retry_suffix",
]