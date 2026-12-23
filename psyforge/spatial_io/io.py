"""Atomic read/write and session binding for spatial.json v2."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterator

from pfkit.contracts import NAMES, ORDER

from psyforge.spatial_io.models import SpatialDocument, SpatialSnapshot, expected_actor_for_tick

SPATIAL_FILENAME = "spatial.json"
_STAGING_PREFIX = ".spatial_tmp_"


class SpatialIOError(ValueError):
    """Invalid spatial.json layout, binding, or integrity."""


def hash_session_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_session_file(session_path: Path) -> str:
    path = Path(session_path).resolve()
    try:
        return hash_session_bytes(path.read_bytes())
    except OSError as exc:
        raise SpatialIOError(f"missing session file: {path}") from exc


def dump_document(doc: SpatialDocument) -> bytes:
    payload = doc.model_dump(mode="json")
    text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def parse_document(data: bytes) -> SpatialDocument:
    try:
        return SpatialDocument.model_validate_json(data)
    except ValueError as exc:
        raise SpatialIOError("invalid spatial.json schema") from exc


def save_document(
    path: Path,
    doc: SpatialDocument,
    *,
    session_path: Path | None = None,
) -> None:
    target = Path(path).resolve()
    if session_path is not None:
        digest = hash_session_file(session_path)
        if doc.session_sha256 != digest:
            raise SpatialIOError("session_sha256 does not match session file")
    data = dump_document(doc)
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=_STAGING_PREFIX, dir=parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(data)
        os.replace(tmp_path, target)
    except Exception:
        if fd >= 0:
            os.close(fd)
        tmp_path.unlink(missing_ok=True)
        raise


def load_document(path: Path, *, session_path: Path | None = None) -> SpatialDocument:
    spatial_path = Path(path).resolve()
    try:
        raw = spatial_path.read_bytes()
    except OSError as exc:
        raise SpatialIOError(f"missing spatial file: {spatial_path}") from exc
    doc = parse_document(raw)
    if session_path is None:
        session_path = spatial_path.parent / "session.json"
    session_path = Path(session_path).resolve()
    digest = hash_session_file(session_path)
    if doc.session_sha256 != digest:
        raise SpatialIOError("session_sha256 mismatch with session.json")
    session = _read_session(session_path)
    validate_against_session(doc, session)
    return doc


def _read_session(session_path: Path) -> dict[str, Any]:
    try:
        return json.loads(session_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpatialIOError("invalid session.json") from exc


def validate_against_session(doc: SpatialDocument, session: dict[str, Any]) -> None:
    branches = session.get("branches")
    if not isinstance(branches, dict):
        raise SpatialIOError("session branches missing")
    for label in ("A", "B"):
        frames = branches.get(label)
        if not isinstance(frames, list):
            raise SpatialIOError(f"session branch {label} missing")
        stream = doc.branches.A if label == "A" else doc.branches.B
        if len(stream) != len(frames):
            raise SpatialIOError(
                f"spatial branch {label} length {len(stream)} != session {len(frames)}"
            )
        _validate_branch_stream(label, stream, frames)


def _validate_branch_stream(
    label: str,
    snapshots: tuple[SpatialSnapshot, ...],
    session_frames: list[Any],
) -> None:
    for index, (snap, frame) in enumerate(zip(snapshots, session_frames, strict=True)):
        if snap.tick != index:
            raise SpatialIOError(f"{label} tick {snap.tick} at index {index}")
        expected = expected_actor_for_tick(index)
        if snap.actor != expected:
            raise SpatialIOError(f"{label} tick {index} actor mismatch")
        if not isinstance(frame, dict):
            raise SpatialIOError(f"session frame {label}[{index}] invalid")
        speaker = frame.get("speaker")
        if speaker != NAMES[expected]:
            raise SpatialIOError(f"session speaker mismatch at {label} tick {index}")
        _validate_snapshot_objects(label, index, snap)


def _validate_snapshot_objects(label: str, tick: int, snap: SpatialSnapshot) -> None:
    seen_ids: set[str] = set()
    holders: dict[str, str] = {}
    for obj in snap.objects:
        if obj.id in seen_ids:
            raise SpatialIOError(f"duplicate object id {obj.id} at {label} tick {tick}")
        seen_ids.add(obj.id)
        if obj.held_by is None:
            continue
        holder = obj.held_by
        prior = holders.get(holder)
        if prior is not None and prior != obj.id:
            raise SpatialIOError(
                f"figure {holder} holds multiple objects at {label} tick {tick}"
            )
        holders[holder] = obj.id


def iter_runs_with_spatial(runs_root: Path) -> Iterator[Path]:
    """Yield run directories that contain both session.json and spatial.json."""
    root = Path(runs_root).resolve()
    if not root.is_dir():
        return
    candidates = [p for p in root.iterdir() if p.is_dir()]
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for directory in candidates:
        if (directory / "session.json").is_file() and (directory / SPATIAL_FILENAME).is_file():
            yield directory


__all__ = [
    "SPATIAL_FILENAME",
    "SpatialIOError",
    "dump_document",
    "hash_session_bytes",
    "hash_session_file",
    "iter_runs_with_spatial",
    "load_document",
    "parse_document",
    "save_document",
    "validate_against_session",
]