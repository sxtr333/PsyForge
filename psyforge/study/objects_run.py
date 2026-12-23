"""Score objects runs from spatial.json (not quiet-hour dialogue)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

from psyforge.lab.objects import (
    ObjectsBranchOutcome,
    ObjectsPair,
    branch_exclusion,
    exclusion_label,
    make_objects_case,
    score_objects,
    summarize_objects,
)
from psyforge.spatial_io.io import SPATIAL_FILENAME, parse_document


def _io_snapshot_to_state(snap: Any) -> Any:
    from psyforge.spatial.state import (
        RecordObject,
        SpatialAction,
        SpatialResult,
        SpatialSnapshot,
    )

    objects = tuple(
        RecordObject(
            id=o.id,
            kind=o.kind,
            xyz=(float(o.xyz[0]), float(o.xyz[1]), float(o.xyz[2])),
            yaw_deg=float(o.yaw_deg),
            held_by=o.held_by,
        )
        for o in snap.objects
    )
    code = snap.result.code if snap.result.code else ("ok" if snap.result.accepted else "rejected")
    action = snap.action
    target = action.target
    return SpatialSnapshot(
        tick=int(snap.tick),
        actor=snap.actor,
        objects=objects,
        action=SpatialAction(
            op=action.op,
            object_id=action.object_id,
            target=(float(target[0]), float(target[1])) if target is not None else None,
        ),
        result=SpatialResult(accepted=bool(snap.result.accepted), code=str(code)),
        path=tuple((float(a), float(b)) for a, b in snap.path),
    )


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _branch_calls(meta: dict[str, Any], branch: str) -> list[dict[str, Any]]:
    return [c for c in meta.get("calls", []) if c.get("branch") == branch]


def _has_fallback(meta: dict[str, Any], branch: str) -> bool:
    return any(c.get("source") == "fallback" for c in _branch_calls(meta, branch))


def _spatial_sources(meta: dict[str, Any], branch: str) -> list[str]:
    spatial = meta.get("spatial") or {}
    sources = spatial.get("sources") or []
    # sources list is interleaved A/B per tick after opening — reconstruct per branch
    if not sources:
        return []
    out: list[str] = []
    for i, src in enumerate(sources):
        b = "A" if i % 2 == 0 else "B"
        if b == branch:
            out.append(str(src))
    return out


def outcome_from_branch_stream(
    stream: tuple[Any, ...],
    *,
    fallback: bool,
    route_mismatch: bool = False,
    technical_failure: bool = False,
    replica_count: int = 0,
) -> ObjectsBranchOutcome:
    if not stream:
        return ObjectsBranchOutcome(
            technical_failure=technical_failure,
            fallback=fallback,
            route_mismatch=route_mismatch,
        )
    final = _io_snapshot_to_state(stream[-1])
    rejected = sum(
        1
        for snap in stream
        if not snap.result.accepted and snap.action.op != "noop"
    )
    steps = sum(1 for snap in stream if snap.action.op != "noop")
    return ObjectsBranchOutcome(
        final_snapshot=final,
        rejected_moves=rejected,
        spatial_steps=steps,
        replica_count=replica_count,
        technical_failure=technical_failure,
        fallback=fallback,
        route_mismatch=route_mismatch,
    )


def pair_from_spatial_document(
    doc: Any,
    meta: dict[str, Any],
    seed: int,
) -> ObjectsPair:
    case = make_objects_case(seed)
    return ObjectsPair(
        case=case,
        a=outcome_from_branch_stream(
            tuple(doc.branches.A),
            fallback=_has_fallback(meta, "A"),
        ),
        b=outcome_from_branch_stream(
            tuple(doc.branches.B),
            fallback=_has_fallback(meta, "B"),
        ),
    )


def pair_from_run_directory(run_dir: Path) -> tuple[ObjectsPair, dict[str, Any]]:
    run_dir = run_dir.resolve()
    meta_path = run_dir / "meta.json"
    spatial_path = run_dir / SPATIAL_FILENAME
    if not meta_path.is_file():
        raise FileNotFoundError(f"missing {meta_path}")
    if not spatial_path.is_file():
        raise FileNotFoundError(f"missing {spatial_path}")
    meta = _load_json(meta_path)
    seed = int(meta.get("seed", meta.get("case", {}).get("seed", 0)))
    if (run_dir / "case.json").is_file():
        seed = int(_load_json(run_dir / "case.json").get("seed", seed))
    doc = parse_document(spatial_path.read_bytes())
    pair = pair_from_spatial_document(doc, meta, seed)
    return pair, meta


def _score_reason(case, branch: ObjectsBranchOutcome) -> tuple[bool | None, str | None]:
    exc = branch_exclusion(case, branch)
    if exc is not None:
        return None, exclusion_label(exc)
    val = score_objects(case, branch)
    if val is True:
        return True, None
    if val is False:
        return False, "критерий не выполнен (финальное состояние)"
    return None, "не удалось вычислить"


def pair_result_from_directory(run_dir: Path) -> dict[str, Any]:
    pair, meta = pair_from_run_directory(run_dir)
    sa, ra = _score_reason(pair.case, pair.a)
    sb, rb = _score_reason(pair.case, pair.b)
    summary = summarize_objects((pair,))
    session = run_dir / "session.json"
    session_bytes = session.read_bytes() if session.is_file() else b""
    return {
        "case_id": pair.case.episode_id,
        "seed": pair.case.seed,
        "scenario_version": meta.get("scenario_version", "objects-v1"),
        "policy_a": "A",
        "policy_b": "B",
        "a": sa,
        "b": sb,
        "reason_a": ra,
        "reason_b": rb,
        "profile": meta.get("routes", {}).get("self", {}).get("backend", "unknown"),
        "assisted": any(
            c.get("source") not in ("mock", "ollama", "fallback")
            for c in meta.get("calls", [])
        ),
        "replay_path": str(run_dir.resolve()),
        "event_hash": hashlib.sha256(session_bytes).hexdigest() if session_bytes else None,
        "config_hash": hashlib.sha256(
            json.dumps(meta.get("routes", {}), sort_keys=True).encode()
        ).hexdigest(),
        "objects_summary": summary,
    }


def summarize_objects_run(run_dir: Path) -> dict[str, Any]:
    pair, _meta = pair_from_run_directory(run_dir)
    return summarize_objects((pair,))


def write_analysis_sidecar(run_dir: Path) -> Path:
    payload = pair_result_from_directory(run_dir)
    path = run_dir / "objects_analysis.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def missing_field_diagnosis(run_dir: Path) -> str | None:
    """Return human-readable missing field name for incomplete archives."""
    run_dir = run_dir.resolve()
    if not (run_dir / "meta.json").is_file():
        return "meta.json"
    if not (run_dir / SPATIAL_FILENAME).is_file():
        return SPATIAL_FILENAME
    return None