"""Load PF6 study records, verify attempt chain, meeting status, spatial flags."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from psyforge.pf6 import paths

_RECORD = re.compile(r"^\d+-[SDKT0]+$")


def _dump(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(x: Any) -> str:
    return hashlib.sha256(_dump(x).encode()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


# Catalog / UI statuses (SPEC §5).
STATUS_PLANNED = "planned"
STATUS_STARTED = "started"
STATUS_COMPLETE = "complete"
STATUS_PAUSED = "paused"
STATUS_MISSING = "missing"
STATUS_ERROR = "error"
STATUS_DECLINE = "decline"

REPRESENTATIVE_ACTIONS = frozenset({"observe", "move"})


@dataclass
class RunArchive:
    """Loaded OUT/study snapshot (read-only)."""

    out: Path
    study: Path
    protocol: dict
    records: list[dict[str, Any]] = field(default_factory=list)
    plan: dict[str, Any] | None = None
    last_modified_ms: float = 0.0

    def by_key(self) -> dict[tuple[int, str], dict[str, Any]]:
        return {(r["seed"], r["arm"]): r for r in self.records}


def event_address(
    seed: int,
    arm: str,
    wave: int,
    event_id: int,
    attempt: int | None = None,
) -> dict[str, Any]:
    """Stable proof address for one event (SPEC §5)."""
    addr = {"seed": seed, "arm": arm, "wave": wave, "id": event_id}
    if attempt is not None:
        addr["attempt"] = attempt
    return addr


def verify_chain(study: Path) -> list[str]:
    """Verify attempts journal hash chain. Returns list of issues (empty if OK)."""
    issues: list[str] = []
    attempts_dir = study / "attempts"
    if not attempts_dir.is_dir():
        return ["missing attempts directory"]
    files = sorted(attempts_dir.glob("*.json"))
    expected_names = [f"{i:04d}.json" for i in range(1, len(files) + 1)]
    if [f.name for f in files] != expected_names:
        issues.append("attempt filenames not sequential")
    prev = "0" * 64
    for path in files:
        try:
            item = read_json(path)
        except (json.JSONDecodeError, OSError) as exc:
            issues.append(f"{path.name}: unreadable ({exc})")
            continue
        if item.get("prev") != prev:
            issues.append(f"{path.name}: broken prev link")
        payload = {k: v for k, v in item.items() if k != "hash"}
        if item.get("hash") != digest(payload):
            issues.append(f"{path.name}: bad hash")
        if item.get("status") == "reserved":
            issues.append(f"{path.name}: reserved (uncertain)")
        prev = item.get("hash", prev)
    return issues


def _record_issues(record: dict[str, Any], path: Path, *, check_sha: bool) -> list[str]:
    issues: list[str] = []
    stem = f'{record.get("seed")}-{record.get("arm")}'
    if path.stem != stem:
        issues.append(f"{path.name}: stem mismatch")
    if check_sha:
        body = {k: v for k, v in record.items() if k != "sha"}
        if record.get("sha") != digest(body):
            issues.append(f"{path.name}: bad sha")
    return issues


def _link_attempts(record: dict[str, Any], study: Path) -> list[str]:
    issues: list[str] = []
    seed, arm = record["seed"], record["arm"]
    for ev in record.get("events", []):
        att = ev.get("attempt")
        if att is None:
            continue
        ap = study / "attempts" / f"{att:04d}.json"
        if not ap.exists():
            issues.append(f"missing attempt {att:04d} for event {ev.get('id')}")
            continue
        try:
            item = read_json(ap)
            body = json.loads(item["raw"]["message"]["content"])
        except (KeyError, json.JSONDecodeError, TypeError, OSError):
            issues.append(f"attempt {att:04d}: corrupt")
            continue
        key_arm = arm if ev.get("wave") else paths.BASELINE_ARM
        if item.get("status") != "accepted":
            issues.append(f"attempt {att:04d}: not accepted")
        if ev.get("line") != body.get("line") or ev.get("action") != body.get("action"):
            issues.append(f"attempt {att:04d}: text/action mismatch")
        if item.get("key", [])[:3] != [seed, key_arm, ev.get("wave")]:
            issues.append(f"attempt {att:04d}: key mismatch")
    return issues


def load_run(
    out: str | Path | None = None,
    *,
    verify: bool = False,
    check_attempts: bool = False,
) -> RunArchive:
    """Load all study branch files under OUT/study."""
    out_path = paths.resolve_out(out)
    study = paths.study_dir(out_path)
    proto = paths.protocol()
    archive = RunArchive(out=out_path, study=study, protocol=proto)
    if not study.is_dir():
        return archive
    plan_path = study / "plan.json"
    if plan_path.exists():
        archive.plan = read_json(plan_path)
    mtimes: list[float] = []
    for path in sorted(study.glob("*-*.json")):
        if not _RECORD.match(path.stem):
            continue
        try:
            record = read_json(path)
        except (json.JSONDecodeError, OSError):
            if verify:
                raise ValueError(f"corrupt record {path.name}")
            continue
        if not isinstance(record, dict):
            continue
        if verify:
            for msg in _record_issues(record, path, check_sha=True):
                raise ValueError(msg)
            if check_attempts:
                for msg in _link_attempts(record, study):
                    raise ValueError(msg)
        archive.records.append(record)
        mtimes.append(path.stat().st_mtime)
    attempts = study / "attempts"
    if attempts.is_dir():
        mtimes.extend(p.stat().st_mtime for p in attempts.glob("*.json"))
    archive.last_modified_ms = max(mtimes) if mtimes else 0.0
    return archive


def events_for_wave(record: dict[str, Any], wave: int) -> list[dict[str, Any]]:
    return [e for e in record.get("events", []) if e.get("wave") == wave]


def substantive_representative_line(line: str) -> bool:
    text = (line or "").strip()
    return len(text) >= 12 and not text.lower().startswith("…")


def detect_spatial_meeting(events: list[dict[str, Any]]) -> bool:
    """Spatial S episode: place, representative answer, client, close (SPEC §8)."""
    if not events:
        return False
    has_place = False
    rep_ix: int | None = None
    for i, ev in enumerate(events):
        if ev.get("action") == "place":
            has_place = True
        if ev.get("actor") == "representative" and ev.get("action") in REPRESENTATIVE_ACTIONS:
            if substantive_representative_line(ev.get("line", "")):
                rep_ix = i
    if not has_place or rep_ix is None:
        return False
    client_after = any(
        e.get("actor") == "client" and e.get("action") == "speak"
        for e in events[rep_ix + 1 :]
    )
    has_close = any(e.get("action") == "close" for e in events)
    return client_after and has_close


def meeting_status(
    record: dict[str, Any] | None,
    wave: int,
    *,
    planned: bool = True,
) -> str:
    if record is None:
        return STATUS_MISSING if not planned else STATUS_PLANNED
    events = events_for_wave(record, wave)
    opens = [e for e in events if e.get("action") == "open"]
    closes = [e for e in events if e.get("action") == "close"]
    if not opens:
        return STATUS_MISSING if record.get("state") == "running" else STATUS_PLANNED
    if any(e.get("action") == "error" for e in events):
        return STATUS_ERROR
    if any(e.get("action") == "decline" for e in events) and not detect_spatial_meeting(events):
        return STATUS_DECLINE
    if opens and not closes:
        return STATUS_STARTED
    if closes:
        st = record.get("state", "")
        if st in ("paused", "withdrawn") and wave == max(
            (e.get("wave", 0) for e in record.get("events", []) if e.get("action") == "open"),
            default=wave,
        ):
            return STATUS_PAUSED
        return STATUS_COMPLETE
    return STATUS_STARTED


def list_meetings(archive: RunArchive) -> list[dict[str, Any]]:
    """Flatten seed × arm × meeting wave into catalog rows."""
    proto = archive.protocol
    seeds = proto["seeds"]
    by = archive.by_key()
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        for arm in paths.ARMS:
            rec = by.get((seed, arm))
            for wave in paths.MEETING_WAVES:
                evs = events_for_wave(rec, wave) if rec else []
                reply_count = sum(
                    1
                    for e in evs
                    if e.get("actor") in ("client", "guide", "representative")
                    and e.get("action") in ("speak", "observe", "move", "place")
                )
                duration_ms = 0
                if evs:
                    duration_ms = max(e.get("end_ms", 0) for e in evs) - min(
                        e.get("start_ms", 0) for e in evs
                    )
                preview = ""
                for e in evs:
                    if e.get("actor") in ("client", "guide") and e.get("line"):
                        preview = e["line"][:120]
                        break
                status = meeting_status(rec, wave, planned=rec is None)
                rows.append(
                    {
                        "seed": seed,
                        "arm": arm,
                        "wave": wave,
                        "method": proto["methods"][arm]["name"],
                        "topic": paths.topic_for_wave(wave) or "",
                        "preview": preview,
                        "duration_ms": duration_ms,
                        "reply_count": reply_count,
                        "status": status,
                        "spatial": detect_spatial_meeting(evs) if arm == "S" else False,
                        "origin": rec.get("origin") if rec else None,
                        "trajectory_state": rec.get("state") if rec else None,
                    }
                )
    return rows


def load_bundle(out: str | Path | None = None, *, verify: bool = False) -> dict[str, Any]:
    """Re-export for BOARD contract (implementation in catalog)."""
    from psyforge.pf6.catalog import load_bundle as _load_bundle

    return _load_bundle(out, verify=verify)


def snapshot_at(record: dict[str, Any], t_ms: int) -> dict[str, Any]:
    """Player state at timeline position (Godot bridge)."""
    events = record.get("events", [])
    current: dict[str, Any] | None = None
    figures: dict[str, str] = {}
    arm = record.get("arm", "")
    for ev in events:
        if ev.get("start_ms", 0) > t_ms:
            break
        if ev.get("figures") is not None:
            figures = dict(ev["figures"])
        if ev.get("action") in ("speak", "observe", "move", "place") and ev.get("actor") != "world":
            current = ev
    actors: list[str] = ["guide", "client"]
    if arm == "S":
        actors.extend(figures.keys())
    place_coords = {k: paths.PLACES.get(v, v) for k, v in figures.items()}
    return {
        "figures": place_coords,
        "actors": actors,
        "line": current.get("line") if current else None,
        "speaker": current.get("actor") if current else None,
        "role": current.get("role") if current else None,
        "event_id": current.get("id") if current else None,
        "wave": current.get("wave") if current else None,
    }