"""Screen-only projection of an independently replay-validated LOCAL ledger."""
from __future__ import annotations

from copy import deepcopy

from . import dialogue, evidence, research


_SYSTEM_LINES = {
    "nomination": "Роли названы протоколом.",
    "role_accepted": "Согласие на роли зафиксировано протоколом.",
    "placement_accepted": "Исходная постановка зафиксирована протоколом.",
    "role_release": "Назначения ролей сняты.",
    "request_sent": "Запрос отправлен.",
    "request_received": "Запрос получен. Время пока не подтверждено.",
    "request_undelivered": "Запрос не доставлен.",
    "slot_status": "Записанный статус слота",
}


def _branch(seed: int, condition: str, record: dict) -> dict:
    scene = {
        "chapter": "S01", "title": "Пустое кресло", "world_id": "W1", "phase": "before_meeting",
        "facts": {"guide_present": False, "request_attempted": False, "request_received": False, "time_confirmed": False},
        "figures": {}, "roles": {},
        "objects": {"time_card": {"holder": "table", "status": "visible"}},
    }
    t0 = deepcopy(scene)
    events = []
    for row in record["events"]:
        old_phase = scene["phase"]
        event_id, kind = row["id"], row["kind"]
        if event_id == "opening":
            scene["phase"] = "entry"
            scene["facts"]["guide_present"] = True
        elif kind == "placement_accepted":
            for idx, position in enumerate(row["positions"], 1):
                fid = f"f{idx}"
                x, z = position["xz"]
                scene["figures"][fid] = {"x": x, "z": z, "placed": True, "yaw": 0.0, "label": position["role"]}
                scene["roles"][fid] = {"label": position["role"]}
        elif kind == "role_release":
            scene["roles"].clear()
            scene["figures"].clear()
        elif event_id == "w2":
            scene.update(world_id="W2", phase="outside_choice")
            scene["facts"]["guide_present"] = False
            scene["objects"]["time_card"] = {"holder": "notice_board", "status": "schedule_changed"}
        elif kind == "request_sent":
            scene["facts"]["request_attempted"] = True
            scene["objects"]["request"] = {"holder": "channel", "status": "submitted"}
        elif kind == "request_received":
            scene["facts"]["request_received"] = True
            scene["objects"].update(request={"holder": "staff", "status": "received"},
                                    receipt={"holder": "client", "status": "received"})
        elif kind == "request_undelivered":
            scene["objects"]["request"] = {"holder": "client", "status": "undelivered"}
        if event_id == "slot-4":
            old_phase = "reaction"
        line = row.get("line", row.get("text", _SYSTEM_LINES.get(kind, "")))
        if kind == "slot_status":
            source_reason = row.get("reason")
            reason = "остановка по машинному коду" if source_reason == "explicit_stop" else source_reason or "не указано"
            line += f": {row.get('status', 'UNKNOWN')} ({reason})."
        events.append({
            "id": event_id, "ordinal": len(events) + 1, "line": line,
            "type": kind, "action": row.get("action"), "actor_id": {"deputy": "f2"}.get(row.get("speaker"), row.get("speaker")),
            "source": row["source"], "world_id": scene["world_id"], "phase": old_phase,
            "snapshot": deepcopy(scene), "memory_refs": [], "cause_refs": row.get("cause_refs", []),
            "ledger_sha256": row["sha256"], "attempt_ref": row.get("attempt_ref"),
        })
    latest = next((e for e in reversed(events) if e["source"] == dialogue.PRODUCTION and e["line"]), None)
    notice = (f"Qwen · {latest['action']} · {latest['line']}"
              if latest is not None else "Достоверная реплика модели в этой ветке не записана.")
    state = {**scene, "phase": "recording", "branch_id": f"local-{seed}-{condition}", "seed": seed,
             "t0": t0, "events": events, "notice": notice}
    return {"state": state, "actions": [], "research": research.project(events),
            "report": research.chapter_report(state), "runtime": True,
            "recording": True, "Y": record["Y"], "complete": record["complete"],
            "missing_reason": record["missing_reason"], "slots": record["slots"],
            "latest": latest}


def load() -> dict:
    report = evidence.verify()
    if not report.get("verified") or report.get("origin") != dialogue.PRODUCTION:
        raise ValueError(f"Достоверной локальной серии пока нет: {report.get('reason') or report.get('status', 'UNKNOWN')}.")
    pivots = [
        {"seed": row["seed"], "eligible": row["eligible"], "complete": row["complete"],
         "branches": {condition: _branch(row["seed"], condition, record)
                      for condition, record in row["branches"].items()}}
        for row in report["pairs"]
    ]
    stats = dict(report["stats"] or {})
    stats["null_delta_checks"] = research.local_null_delta_checks(stats, pivots)
    return {
        "model": report["model"], "digest": report["model_digest"], "status": report["status"],
        "stats": stats,
        "pivots": pivots,
    }
