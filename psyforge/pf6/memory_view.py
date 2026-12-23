"""Context refs actually passed into the next PF6 meeting turn (from study events)."""

from __future__ import annotations

from typing import Any


def context_refs_by_event(branch: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    index = {e["id"]: e for e in branch.get("events", [])}
    for ev in branch.get("events", []):
        refs = ev.get("context_refs")
        if not refs:
            continue
        resolved = []
        for rid in refs:
            src = index.get(rid)
            if not src:
                resolved.append(dict(ref=rid, missing=True))
                continue
            resolved.append(
                dict(
                    ref=rid,
                    actor=src.get("actor"),
                    wave=src.get("wave"),
                    action=src.get("action"),
                    line=src.get("line"),
                )
            )
        rows.append(
            dict(
                event_id=ev["id"],
                wave=ev.get("wave"),
                actor=ev.get("actor"),
                action=ev.get("action"),
                context_refs=list(refs),
                resolved=resolved,
            )
        )
    return rows


def memory_trace(branch: dict[str, Any]) -> list[dict[str, Any]]:
    """Chronological list of memory snapshots attached to generative turns."""
    return context_refs_by_event(branch)


def memory_for_next_meeting(branch: dict[str, Any], after_wave: int) -> dict[str, Any] | None:
    """
    Memory available at the start of the meeting after ``after_wave``.

    PF6 protocol passes ``history`` / ``last_codes`` into the first client slot (slot 1)
    of wave+1; we take the earliest client-row with context_refs on that wave.
    """
    target = after_wave + 1
    if target > 3:
        return None
    candidates = [
        e
        for e in branch.get("events", [])
        if e.get("wave") == target and e.get("actor") == "client" and e.get("context_refs")
    ]
    if not candidates:
        return dict(
            after_wave=after_wave,
            meeting_wave=target,
            found=False,
            context_refs=[],
            note="Клиентский ход со ссылками на память ещё не опубликован.",
        )
    first = min(candidates, key=lambda e: e["id"])
    index = {e["id"]: e for e in branch.get("events", [])}
    resolved = [
        dict(
            ref=r,
            actor=index[r].get("actor"),
            wave=index[r].get("wave"),
            line=index[r].get("line"),
        )
        for r in first["context_refs"]
        if r in index
    ]
    return dict(
        after_wave=after_wave,
        meeting_wave=target,
        found=True,
        event_id=first["id"],
        context_refs=list(first["context_refs"]),
        resolved=resolved,
    )