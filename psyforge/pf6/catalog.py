"""Meeting index and default playback pick for PF6 home screen."""

from __future__ import annotations

from typing import Any

from psyforge.pf6 import archive, paths

# Re-export status constants for UI
STATUS_PLANNED = archive.STATUS_PLANNED
STATUS_STARTED = archive.STATUS_STARTED
STATUS_COMPLETE = archive.STATUS_COMPLETE
STATUS_PAUSED = archive.STATUS_PAUSED
STATUS_MISSING = archive.STATUS_MISSING
STATUS_ERROR = archive.STATUS_ERROR
STATUS_DECLINE = archive.STATUS_DECLINE


def _labels() -> dict[str, str]:
    import sys

    kit = str(paths.KIT)
    if kit not in sys.path:
        sys.path.insert(0, kit)
    try:
        import report as pf6_report

        return dict(pf6_report.LABELS)
    except Exception:
        return {
            "speak": "реплика",
            "open": "встреча",
            "close": "завершение",
            "effect": "следствие по коду",
            "situation": "ситуация",
            "error": "сбой",
        }


def _stats(records: list[dict[str, Any]]) -> dict[str, Any]:
    origin = records[0]["origin"] if records else None
    spatial_seeds = sorted(
        {r["seed"] for r in records if r.get("summary", {}).get("spatial") and r.get("arm") == "S"}
    )
    return {
        "origin": origin,
        "records": len(records),
        "spatial_summary_flags": len(spatial_seeds),
        "trajectories_complete": sum(1 for r in records if r.get("state") == "complete"),
    }


def _load_findings(out_path) -> Any:
    p = out_path / "findings.json"
    if not p.is_file():
        return {}
    import json

    return json.loads(p.read_text(encoding="utf-8"))


def build_catalog(arch: archive.RunArchive) -> list[dict[str, Any]]:
    return archive.list_meetings(arch)


def pick_default_meeting(meetings: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Default home pick (SPEC §1):
    1) first completed LOCAL S with spatial + substantive rep (seed order)
    2) else first incomplete with mark
    3) else D
    4) else any fragment
    """
    def sort_key(m: dict[str, Any]) -> tuple:
        return (m["seed"], m["wave"])

    sorted_rows = sorted(meetings, key=sort_key)

    for m in sorted_rows:
        if (
            m["arm"] == "S"
            and m["origin"] == "local"
            and m["trajectory_state"] == "complete"
            and m["spatial"]
            and m["status"] == STATUS_COMPLETE
        ):
            return {**m, "pick_reason": "complete_local_spatial_s", "incomplete_mark": False}

    for m in sorted_rows:
        if (
            m["arm"] == "S"
            and m["origin"] == "fixture"
            and m["trajectory_state"] == "complete"
            and m["spatial"]
            and m["status"] == STATUS_COMPLETE
        ):
            return {
                **m,
                "pick_reason": "complete_fixture_spatial_s",
                "incomplete_mark": True,
                "trust_note": "TEST fixture — не LOCAL Qwen",
            }

    for m in sorted_rows:
        if m["status"] in (STATUS_STARTED, STATUS_PAUSED, STATUS_MISSING, STATUS_PLANNED) and m.get(
            "preview"
        ):
            return {**m, "pick_reason": "incomplete_fragment", "incomplete_mark": True}

    for m in sorted_rows:
        if m["arm"] == "D" and m["status"] == STATUS_COMPLETE:
            return {**m, "pick_reason": "fallback_dialogue", "incomplete_mark": False}

    for m in sorted_rows:
        if m["status"] not in (STATUS_MISSING, STATUS_PLANNED) or m.get("preview"):
            return {**m, "pick_reason": "any_fragment", "incomplete_mark": m["status"] != STATUS_COMPLETE}

    if sorted_rows:
        m = sorted_rows[0]
        return {**m, "pick_reason": "empty_archive_placeholder", "incomplete_mark": True}

    return {
        "seed": None,
        "arm": None,
        "wave": None,
        "pick_reason": "no_data",
        "incomplete_mark": True,
    }


def _playback_ready(arch: archive.RunArchive) -> bool:
    """True when at least one non-T0 branch has events worth opening."""
    for record in arch.records:
        if record.get("arm") == "T0":
            continue
        if record.get("events"):
            return True
    return False


def load_bundle(out: str | None = None, *, verify: bool = False) -> dict[str, Any]:
    """
    Godot / bridge entry: single offline payload.

    Interface (fixed):
      load_bundle(out) -> {records, meetings, methods, labels, stats, findings, source, ...}
      meeting_events(seed, arm) -> events  (see psyforge.pf6.meeting_events)
      snapshot_at(seed, arm, t_ms) -> figures/actors/line  (see psyforge.pf6.snapshot_at)

    If LOCAL study has no playable meetings, falls back to OUT/fixture (marked TEST).
    """
    out_path = paths.resolve_out(out)
    local_arch = archive.load_run(out_path, verify=False)
    local_chain = (
        archive.verify_chain(local_arch.study) if local_arch.study.is_dir() else ["no study dir"]
    )
    trust: dict[str, Any] = {
        "local_records": len(local_arch.records),
        "local_chain_issues": local_chain,
        "using_fixture": False,
        "reason": None,
    }
    arch = local_arch
    if not _playback_ready(local_arch):
        fixture_root = out_path / "fixture"
        if (fixture_root / "study").is_dir():
            arch = archive.load_run(fixture_root, verify=verify)
            trust["using_fixture"] = True
            trust["reason"] = (
                "LOCAL study без полных встреч (часто UNCERTAIN/timeout). "
                "Показан помеченный TEST fixture."
            )
        elif verify:
            arch = archive.load_run(out_path, verify=verify)
    elif verify:
        arch = archive.load_run(out_path, verify=verify)

    proto = arch.protocol
    meetings = build_catalog(arch)
    chain_issues = archive.verify_chain(arch.study) if arch.study.is_dir() else ["no study dir"]
    findings_home = (out_path / "fixture") if trust["using_fixture"] else out_path
    return {
        "records": arch.records,
        "meetings": meetings,
        "methods": {k: v["name"] for k, v in proto["methods"].items()},
        "goal": proto.get("goal"),
        "display": proto.get("display"),
        "case": proto.get("case"),
        "labels": _labels(),
        "stats": {
            **_stats(arch.records),
            "attempt_chain_ok": not chain_issues,
            "attempt_chain_issues": chain_issues,
            "updated_ms": arch.last_modified_ms,
        },
        "findings": _load_findings(findings_home),
        "source": arch.records[0]["origin"] if arch.records else None,
        "default_pick": pick_default_meeting(meetings),
        "out": str(out_path),
        "data_root": str(arch.out),
        "trust": trust,
        "protocol": {
            "id": proto.get("id"),
            "display": proto.get("display"),
            "goal": proto.get("goal"),
            "methods": proto.get("methods"),
        },
    }