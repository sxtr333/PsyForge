"""Parse combined spatial turn JSON from model text."""
from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from pfkit.contracts import Decision

from psyforge.providers._parse import unwrap_json_text

from .models import SpatialCommand, SpatialTurn

_DECISION_KEYS = frozenset({"action", "slot", "line", "mood", "dx", "dz", "yaw"})
_CMD_KEYS = frozenset({"op", "object_id", "target"})


def parse_spatial_turn_json(content: str | None) -> SpatialTurn:
    if content is None:
        raise ValueError("invalid_json")
    stripped = unwrap_json_text(content)
    if not stripped:
        raise ValueError("invalid_json")
    try:
        data: Any = json.loads(stripped)
    except json.JSONDecodeError:
        raise ValueError("invalid_json") from None
    if not isinstance(data, dict):
        raise ValueError("invalid_json")
    data = dict(data)
    from pfkit.contracts import SLOTS

    act = data.get("action")
    if act in ("take", "put", "move", "noop"):
        data["action"] = "pass"
    if data.get("slot") not in SLOTS:
        data["slot"] = None
    decision_payload = {k: data[k] for k in _DECISION_KEYS if k in data}
    cmd_payload = {k: data[k] for k in _CMD_KEYS if k in data}
    if set(data.keys()) - _DECISION_KEYS - _CMD_KEYS:
        raise ValueError("invalid_spatial_turn")
    try:
        decision = Decision.model_validate(decision_payload)
        cmd = SpatialCommand.model_validate(cmd_payload)
    except ValidationError:
        raise ValueError("invalid_spatial_turn") from None
    return SpatialTurn(decision=decision, cmd=cmd)


__all__ = ["parse_spatial_turn_json"]