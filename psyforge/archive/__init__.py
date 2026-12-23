"""Persist Pair runs and export Godot-safe session projections."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from pfkit.contracts import FIGURES, NAMES, ORDER, Case, Pair, Record
from psyforge.spatial_io.io import (
    SPATIAL_FILENAME,
    SpatialIOError,
    dump_document,
    hash_session_bytes,
    load_document,
    validate_against_session,
)
from psyforge.spatial_io.models import SpatialDocument

_CASE = "case.json"
_EVENTS = "events.jsonl"
_SESSION = "session.json"
_META = "meta.json"
_SUMMARY = "summary.json"
_SPATIAL = SPATIAL_FILENAME

SCHEMA_VERSION = 1
_STAGING_DIR_PREFIX = ".psyforge_tmp_"

_METADATA_KEYS = frozenset({
    "run_id",
    "scenario_version",
    "code_version",
    "routes",
    "prompt_hashes",
    "calls",
    "summary",
})
_OPTIONAL_METADATA_KEYS = frozenset({"spatial"})
_CALL_KEYS = frozenset({
    "branch",
    "tick",
    "source",
    "attempts",
    "elapsed_ms",
    "input_tokens",
    "output_tokens",
    "error",
})
_HASH_NAMES = (_CASE, _EVENTS, _SESSION, _SUMMARY)


class ArchiveError(ValueError):
    """Invalid archive input, layout, or integrity."""


def export_session(pair: Pair) -> dict[str, Any]:
    roles = [NAMES[k] for k in FIGURES]
    branches: dict[str, list[dict[str, Any]]] = {}
    for label, stream in (("A", pair.a), ("B", pair.b)):
        frames: list[dict[str, Any]] = []
        for rec in stream:
            poses = [[p.x, p.z, p.yaw, p.mood] for p in rec.public.poses]
            frames.append({
                "speaker": NAMES[rec.public.actor],
                "line": rec.public.line,
                "poses": poses,
            })
        branches[label] = frames
    return {"roles": roles, "branches": branches}


def save(
    directory: Path,
    pair: Pair,
    metadata: dict[str, Any],
    *,
    spatial: SpatialDocument | None = None,
) -> None:
    target = Path(directory).resolve()
    _validate_metadata(metadata)
    _validate_pair(pair)
    if target.exists():
        raise FileExistsError(f"archive target already exists: {target}")
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=_STAGING_DIR_PREFIX, dir=parent))
    try:
        case_bytes = _json_file(pair.case.model_dump(mode="json"))
        events_bytes = _events_bytes(pair)
        session_obj = export_session(pair)
        session_bytes = _json_file(session_obj)
        summary_bytes = _json_file(metadata["summary"])
        payload_files: list[tuple[str, bytes]] = [
            (_CASE, case_bytes),
            (_EVENTS, events_bytes),
            (_SESSION, session_bytes),
            (_SUMMARY, summary_bytes),
        ]
        spatial_bytes: bytes | None = None
        if spatial is not None:
            digest = hash_session_bytes(session_bytes)
            if spatial.session_sha256 != digest:
                raise ArchiveError("spatial session_sha256 does not match session export")
            validate_against_session(spatial, session_obj)
            spatial_bytes = dump_document(spatial)
            payload_files.append((_SPATIAL, spatial_bytes))
        hashes = {name: _sha256(data) for name, data in payload_files}
        meta_obj = {
            "schema_version": SCHEMA_VERSION,
            "run_id": metadata["run_id"],
            "seed": pair.case.seed,
            "scenario_version": metadata["scenario_version"],
            "code_version": metadata["code_version"],
            "routes": metadata["routes"],
            "prompt_hashes": metadata["prompt_hashes"],
            "calls": metadata["calls"],
            "sha256": hashes,
        }
        if metadata.get("spatial") is not None:
            meta_obj["spatial"] = metadata["spatial"]
        _write_bytes(staging / _CASE, case_bytes)
        _write_bytes(staging / _EVENTS, events_bytes)
        _write_bytes(staging / _SESSION, session_bytes)
        _write_bytes(staging / _SUMMARY, summary_bytes)
        if spatial_bytes is not None:
            _write_bytes(staging / _SPATIAL, spatial_bytes)
        _write_bytes(staging / _META, _json_file(meta_obj))
        os.rename(staging, target)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def load(directory: Path) -> Pair:
    root = Path(directory).resolve()
    if not root.is_dir():
        raise ArchiveError(f"missing archive directory: {root}")
    try:
        case = Case.model_validate_json((root / _CASE).read_bytes())
    except (OSError, ValueError) as exc:
        raise ArchiveError(f"invalid {_CASE}") from exc
    try:
        meta = json.loads((root / _META).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArchiveError(f"invalid {_META}") from exc
    if meta.get("schema_version") != SCHEMA_VERSION:
        raise ArchiveError("unsupported schema_version")
    if meta.get("seed") != case.seed:
        raise ArchiveError("seed mismatch")
    _verify_file_hashes(root, meta)
    records = _read_events(root / _EVENTS)
    if len(records) != 20:
        raise ArchiveError("events length must be 20")
    pair = Pair(case=case, a=tuple(records[:10]), b=tuple(records[10:]))
    _validate_pair(pair)
    try:
        session_disk = json.loads((root / _SESSION).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArchiveError(f"invalid {_SESSION}") from exc
    if session_disk != export_session(pair):
        raise ArchiveError("session projection mismatch")
    spatial_path = root / _SPATIAL
    if spatial_path.is_file():
        try:
            load_document(spatial_path, session_path=root / _SESSION)
        except SpatialIOError as exc:
            raise ArchiveError("spatial binding failed") from exc
    return pair


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_file(obj: Any) -> bytes:
    text = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def _write_bytes(path: Path, data: bytes) -> None:
    path.write_bytes(data)


def _events_bytes(pair: Pair) -> bytes:
    parts = [
        json.dumps(
            rec.model_dump(mode="json"),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        for rec in (*pair.a, *pair.b)
    ]
    return ("\n".join(parts) + "\n").encode("utf-8")


def _read_events(path: Path) -> list[Record]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ArchiveError(f"missing {_EVENTS}") from exc
    lines = [line for line in raw.splitlines() if line.strip()]
    if not lines:
        raise ArchiveError("empty events journal")
    records: list[Record] = []
    for index, line in enumerate(lines):
        try:
            records.append(Record.model_validate_json(line.encode("utf-8")))
        except ValueError as exc:
            raise ArchiveError(f"invalid events line {index}") from exc
    return records


def _verify_file_hashes(root: Path, meta: dict[str, Any]) -> None:
    stored = meta.get("sha256")
    if not isinstance(stored, dict):
        raise ArchiveError("missing sha256 map")
    for name in _HASH_NAMES:
        if name not in stored:
            raise ArchiveError(f"missing hash for {name}")
    for name in _HASH_NAMES:
        try:
            data = (root / name).read_bytes()
        except OSError as exc:
            raise ArchiveError(f"missing archived file {name}") from exc
        if _sha256(data) != stored[name]:
            raise ArchiveError(f"hash mismatch for {name}")
    stored_spatial = stored.get(_SPATIAL)
    has_spatial = (root / _SPATIAL).is_file()
    if stored_spatial is not None:
        if not has_spatial:
            raise ArchiveError(f"missing archived file {_SPATIAL}")
        data = (root / _SPATIAL).read_bytes()
        if _sha256(data) != stored_spatial:
            raise ArchiveError(f"hash mismatch for {_SPATIAL}")
    elif has_spatial:
        raise ArchiveError(f"unexpected {_SPATIAL} without meta sha256 entry")


def _validate_metadata(metadata: dict[str, Any]) -> None:
    if not isinstance(metadata, dict):
        raise ArchiveError("metadata must be a dict")
    extra = set(metadata) - _METADATA_KEYS - _OPTIONAL_METADATA_KEYS
    if extra:
        raise ArchiveError(f"unexpected metadata keys: {sorted(extra)}")
    missing = _METADATA_KEYS - set(metadata)
    if missing:
        raise ArchiveError(f"missing metadata keys: {sorted(missing)}")
    if not isinstance(metadata["run_id"], str) or not metadata["run_id"].strip():
        raise ArchiveError("run_id must be a non-empty string")
    for key in ("scenario_version", "code_version"):
        if not isinstance(metadata[key], str):
            raise ArchiveError(f"{key} must be a string")
    if not isinstance(metadata["routes"], dict) or not metadata["routes"]:
        raise ArchiveError("routes must be a non-empty dict")
    if not isinstance(metadata["prompt_hashes"], dict) or not metadata["prompt_hashes"]:
        raise ArchiveError("prompt_hashes must be a non-empty dict")
    if not isinstance(metadata["summary"], dict):
        raise ArchiveError("summary must be a dict")
    spatial_extra = metadata.get("spatial")
    if spatial_extra is not None and not isinstance(spatial_extra, dict):
        raise ArchiveError("spatial metadata must be a dict when present")
    if not isinstance(metadata["calls"], list):
        raise ArchiveError("calls must be a list")
    if len(metadata["calls"]) != 16:
        raise ArchiveError("calls must contain exactly 16 working moves")
    seen: set[tuple[str, int]] = set()
    for index, call in enumerate(metadata["calls"]):
        if not isinstance(call, dict):
            raise ArchiveError(f"calls[{index}] must be an object")
        extra_call = set(call) - _CALL_KEYS
        if extra_call:
            raise ArchiveError(f"unexpected keys in calls[{index}]: {sorted(extra_call)}")
        missing_call = _CALL_KEYS - set(call)
        if missing_call:
            raise ArchiveError(f"missing keys in calls[{index}]: {sorted(missing_call)}")
        branch, tick = call["branch"], call["tick"]
        if branch not in ("A", "B"):
            raise ArchiveError(f"calls[{index}] has invalid branch")
        if not isinstance(tick, int) or tick < 2 or tick > 9:
            raise ArchiveError(f"calls[{index}] tick must be 2..9")
        key = (branch, tick)
        if key in seen:
            raise ArchiveError(f"duplicate call for {key}")
        seen.add(key)
        if call["source"] not in ("intro", "mock", "ollama", "deepseek", "fallback"):
            raise ArchiveError(f"calls[{index}] has invalid source")
        if call["source"] == "intro":
            raise ArchiveError("calls must not include intro ticks")


def _validate_pair(pair: Pair) -> None:
    for label, stream in (("A", pair.a), ("B", pair.b)):
        if len(stream) != 10:
            raise ArchiveError(f"branch {label} must have 10 records")
        for tick, rec in enumerate(stream):
            if rec.branch != label:
                raise ArchiveError(f"branch mismatch at {label} tick {tick}")
            if rec.public.tick != tick:
                raise ArchiveError(f"tick mismatch at {label} position {tick}")
            if rec.public.actor != ORDER[tick]:
                raise ArchiveError(f"actor mismatch at {label} tick {tick}")
        if stream[0].public.poses != pair.case.start:
            raise ArchiveError(f"start poses mismatch on branch {label}")
    if tuple(r.public for r in pair.a[:2]) != tuple(r.public for r in pair.b[:2]):
        raise ArchiveError("opening frames must match across branches")


__all__ = ["export_session", "save", "load", "ArchiveError", "SCHEMA_VERSION"]