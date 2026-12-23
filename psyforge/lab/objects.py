"""Objects scenario metrics (SPEC §6.1) on synthetic spatial finals."""

from __future__ import annotations

import hashlib
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from psyforge.spatial.models import FloorZone, ObjectId
from psyforge.spatial.state import (
    PUT_ZONE_RADIUS,
    RecordObject,
    SpatialAction,
    SpatialResult,
    SpatialSnapshot,
    default_floor_zones,
    zone_contains,
)

ExclusionCode = Literal[
    "technical",
    "fallback",
    "incomplete",
    "route_mismatch",
    "duplicate_case",
]


class SpatialModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ObjectsCase(SpatialModel):
    episode_id: str
    seed: int = Field(ge=0)
    zones: tuple[FloorZone, ...]
    mother_zone_ids: tuple[str, ...]
    brother_zone_ids: tuple[str, ...]
    shared_zone_ids: tuple[str, ...]


class ObjectsBranchOutcome(SpatialModel):
    final_snapshot: SpatialSnapshot | None = None
    rejected_moves: int = Field(ge=0, default=0)
    spatial_steps: int = Field(ge=0, default=0)
    replica_count: int = Field(ge=0, default=0)
    technical_failure: bool = False
    fallback: bool = False
    route_mismatch: bool = False


class ObjectsPair(SpatialModel):
    case: ObjectsCase
    a: ObjectsBranchOutcome
    b: ObjectsBranchOutcome
    routes_fingerprint_a: str = ""
    routes_fingerprint_b: str = ""


_EXCLUSION_RU: dict[ExclusionCode, str] = {
    "technical": "техническая ошибка ветки",
    "fallback": "отказ модели, сработал безопасный fallback",
    "incomplete": "нет финального принятого кадра",
    "route_mismatch": "несогласованные маршруты провайдеров между ветками",
    "duplicate_case": "повтор episode_id в серии",
}


def exclusion_label(code: ExclusionCode) -> str:
    return _EXCLUSION_RU[code]


def make_objects_case(seed: int) -> ObjectsCase:
    zones = default_floor_zones()
    zone_ids = [z.id for z in zones]
    digest = hashlib.sha256(f"objects-v1/{seed}".encode()).digest()
    mother = {zone_ids[digest[0] % 2]}
    brother = {zone_ids[digest[1] % 2]}
    shared = mother & brother
    if not shared:
        mother.add(zone_ids[0])
        brother.add(zone_ids[0])
        shared = {zone_ids[0]}
    return ObjectsCase(
        episode_id=f"objects-{seed}",
        seed=seed,
        zones=zones,
        mother_zone_ids=tuple(sorted(mother)),
        brother_zone_ids=tuple(sorted(brother)),
        shared_zone_ids=tuple(sorted(shared)),
    )


def _zones_for_ids(case: ObjectsCase, ids: tuple[str, ...]) -> tuple[FloorZone, ...]:
    lookup = {z.id: z for z in case.zones}
    return tuple(lookup[i] for i in ids if i in lookup)


def _cube_on_shared_floor(case: ObjectsCase, snapshot: SpatialSnapshot) -> bool:
    cube: RecordObject | None = None
    for obj in snapshot.objects:
        if obj.id == "cube":
            cube = obj
            break
    if cube is None or cube.held_by is not None:
        return False
    x, _, z = cube.xyz
    shared_zones = _zones_for_ids(case, case.shared_zone_ids)
    return zone_contains(shared_zones, x, z)


def branch_exclusion(case: ObjectsCase, branch: ObjectsBranchOutcome) -> ExclusionCode | None:
    _ = case
    if branch.technical_failure:
        return "technical"
    if branch.fallback:
        return "fallback"
    if branch.route_mismatch:
        return "route_mismatch"
    if branch.final_snapshot is None:
        return "incomplete"
    return None


def score_objects(case: ObjectsCase, branch: ObjectsBranchOutcome) -> bool | None:
    reason = branch_exclusion(case, branch)
    if reason is not None:
        return None
    assert branch.final_snapshot is not None
    snap = branch.final_snapshot
    if not snap.result.accepted and snap.action.op != "noop":
        return False
    return _cube_on_shared_floor(case, snap)


def _reject_rate(branch: ObjectsBranchOutcome) -> float | None:
    if branch.spatial_steps <= 0:
        return None
    return branch.rejected_moves / branch.spatial_steps


def summarize_objects(
    pairs: tuple[ObjectsPair, ...],
    *,
    routes_must_match: bool = True,
) -> dict[str, Any]:
    seen: set[str] = set()
    cases_out: list[dict[str, Any]] = []
    n_valid = 0
    n_excluded = 0
    n_incomplete = 0
    missing_a = 0
    missing_b = 0
    wins_a = wins_b = ties = 0
    sum_a = sum_b = 0.0

    for pair in pairs:
        if pair.case.episode_id in seen:
            raise ValueError("duplicate episode_id")
        seen.add(pair.case.episode_id)

        branch_a = pair.a
        branch_b = pair.b
        if routes_must_match and pair.routes_fingerprint_a and pair.routes_fingerprint_b:
            if pair.routes_fingerprint_a != pair.routes_fingerprint_b:
                if not branch_a.route_mismatch:
                    branch_a = branch_a.model_copy(update={"route_mismatch": True})
                if not branch_b.route_mismatch:
                    branch_b = branch_b.model_copy(update={"route_mismatch": True})

        exc_a = branch_exclusion(pair.case, branch_a)
        exc_b = branch_exclusion(pair.case, branch_b)

        sa = score_objects(pair.case, branch_a)
        sb = score_objects(pair.case, branch_b)

        if exc_a == "incomplete" or exc_b == "incomplete":
            n_incomplete += 1

        if sa is None:
            missing_a += 1
        if sb is None:
            missing_b += 1

        delta: int | None
        if sa is None or sb is None:
            n_excluded += 1
            delta = None
            reasons = tuple(
                r
                for r in (
                    exclusion_label(exc_a) if exc_a else None,
                    exclusion_label(exc_b) if exc_b else None,
                )
                if r
            )
        else:
            n_valid += 1
            ai, bi = int(sa), int(sb)
            sum_a += ai
            sum_b += bi
            delta = bi - ai
            reasons = ()
            if delta < 0:
                wins_a += 1
            elif delta > 0:
                wins_b += 1
            else:
                ties += 1

        cases_out.append(
            {
                "episode_id": pair.case.episode_id,
                "seed": pair.case.seed,
                "a": sa,
                "b": sb,
                "delta": delta,
                "exclusion_reasons": reasons,
                "reject_rate_a": _reject_rate(branch_a),
                "reject_rate_b": _reject_rate(branch_b),
                "replicas_a": branch_a.replica_count,
                "replicas_b": branch_b.replica_count,
                "shared_zones": list(pair.case.shared_zone_ids),
            }
        )

    n_total = len(pairs)
    rate_a = (sum_a / n_valid) if n_valid else None
    rate_b = (sum_b / n_valid) if n_valid else None
    delta_pp = (100.0 * (sum_b - sum_a) / n_valid) if n_valid else None

    return {
        "n_total": n_total,
        "n_valid": n_valid,
        "n_excluded": n_excluded,
        "n_incomplete": n_incomplete,
        "missing_a": missing_a,
        "missing_b": missing_b,
        "rate_a": rate_a,
        "rate_b": rate_b,
        "delta_pp": delta_pp,
        "wins_a": wins_a,
        "wins_b": wins_b,
        "ties": ties,
        "cases": cases_out,
    }


def score_objects_alternate_rules(case: ObjectsCase, branch: ObjectsBranchOutcome) -> bool | None:
    """Counterfactual scorer: any floor zone marker counts (broader than shared-only)."""
    reason = branch_exclusion(case, branch)
    if reason is not None:
        return None
    assert branch.final_snapshot is not None
    snap = branch.final_snapshot
    cube = next((o for o in snap.objects if o.id == "cube"), None)
    if cube is None or cube.held_by is not None:
        return False
    x, _, z = cube.xyz
    return zone_contains(case.zones, x, z)


def make_final_snapshot(
    *,
    tick: int,
    cube_xyz: tuple[float, float, float],
    held_by: Literal["mother", "self", "brother"] | None,
    zone_id_for_put: str | None = None,
) -> SpatialSnapshot:
    """Test helper: one accepted put/noop frame."""
    objects = (
        RecordObject(id="cube", kind="cube", xyz=cube_xyz, yaw_deg=0.0, held_by=held_by),
        RecordObject(id="cylinder", kind="cylinder", xyz=(0.5, 0.224, -1.0), yaw_deg=0.0, held_by=None),
    )
    if zone_id_for_put:
        op: ObjectId | None = "cube"
        accepted = held_by is None
        code = "ok" if accepted else "not_held"
        action = SpatialAction(op="put", object_id=op, target=(cube_xyz[0], cube_xyz[2]))
    else:
        accepted = True
        code = "idle"
        action = SpatialAction(op="noop", object_id=None, target=None)
    return SpatialSnapshot(
        tick=tick,
        actor="self",
        objects=objects,
        action=action,
        result=SpatialResult(accepted=accepted, code=code),
        path=(),
    )


def cube_xyz_in_zone(case: ObjectsCase, zone_id: str, *, success: bool) -> tuple[float, float, float]:
    zone = next(z for z in case.zones if z.id == zone_id)
    if success:
        return (zone.x, 0.224, zone.z)
    return (zone.x, 0.224, zone.z + PUT_ZONE_RADIUS + 0.5)