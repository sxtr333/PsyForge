"""Therapy ↔ life cycle markers derived only from committed events.

Sequence alone is not causation. Simulator-rule consequences are labeled as such.
"""
from __future__ import annotations

from typing import Iterable, Mapping


STAGE_ORDER = (
    "meeting",
    "experience",
    "memory",
    "outside",
    "decision",
    "consequence",
    "retest",
    "next_meeting",
    "conclusion",
)

STAGE_TITLE = {
    "meeting": "Психотерапевтическая встреча",
    "experience": "Новый опыт на встрече",
    "memory": "Запись в индивидуальной памяти",
    "outside": "Возвращение к повседневной жизни",
    "decision": "Самостоятельное решение",
    "consequence": "Последствия",
    "retest": "Повторная ситуация",
    "next_meeting": "Следующая встреча",
    "conclusion": "Промежуточный исследовательский вывод",
}


def _classify(event: Mapping) -> str | None:
    kind = event.get("type") or event.get("kind")
    phase = event.get("world_id")
    action = event.get("action")
    if kind == "recall" or (event.get("quote") and event.get("memory_refs")):
        return "memory"
    if phase == "W1":
        if kind in {"world", "close", "opening"} or action in {"begin", "close_meeting", "finish", "pause"}:
            return "meeting"
        if event.get("actor_id") in {"client", "guide", "representative"}:
            return "experience"
        return "meeting"
    if phase in {"W2", "W4"}:
        if kind in {"receipt", "undelivered", "request_received", "request_undelivered", "talk_held", "talk_missed"}:
            return "consequence"
        if kind == "outside_decision" or action in {
            "contact", "wait", "abstain", "contact_team", "decline_support",
            "propose_talk", "wait_for_mentor", "name_action_outside", "defer_responsibility",
            "repeat_initiative", "repeat_wait", "attend_talk", "miss_talk",
        }:
            return "decision"
        if action in {"advance_world"} or kind == "world":
            return "outside"
        return "outside"
    if phase == "W3":
        if kind in {"return_entry", "consent", "recall"} or action in {"consent_recall", "open_recall"}:
            return "next_meeting"
        if action in {"repeat_initiative", "repeat_wait"}:
            return "retest"
        return "next_meeting"
    return None


def markers(events: Iterable[Mapping]) -> list[dict]:
    """Ordered cycle markers with event refs. Missing stages stay absent, not invented."""
    rows: list[dict] = []
    seen_stages: set[str] = set()
    for event in events:
        stage = _classify(event)
        if stage is None:
            continue
        rule = None
        if stage == "consequence":
            rule = "Последствие задано правилом симулятора (доставка/посещение), не выводом о личности."
        rows.append({
            "stage": stage,
            "title": STAGE_TITLE[stage],
            "event": event.get("id"),
            "line": event.get("line") or event.get("action") or "",
            "world_id": event.get("world_id"),
            "actor_id": event.get("actor_id"),
            "source": event.get("source", "unknown"),
            "simulator_rule": rule,
            "first_of_stage": stage not in seen_stages,
        })
        seen_stages.add(stage)
    return rows


def gaps(events: Iterable[Mapping]) -> list[str]:
    present = {row["stage"] for row in markers(events)}
    missing = [STAGE_TITLE[key] for key in STAGE_ORDER if key not in present and key != "conclusion"]
    return missing


def word_action_gaps(events: Iterable[Mapping]) -> list[dict]:
    """Cabinet ask/hold vs later outside contact/wait on the same theme.

    Different contexts; not proof of relapse or learning.
    """
    room = [e for e in events if e.get("world_id") == "W1" and e.get("actor_id") == "client"
            and e.get("action") in {"ask", "hold"}]
    outside = [e for e in events if e.get("world_id") in {"W2", "W4"} and e.get("actor_id") == "client"
               and e.get("action") in {"contact", "wait", "abstain"}]
    findings = []
    if not room or not outside:
        return findings
    prior, later = room[-1], outside[0]
    aligned = (prior["action"] == "ask" and later["action"] == "contact") or (
        prior["action"] == "hold" and later["action"] == "wait"
    )
    findings.append({
        "kind": "aligned" if aligned else "divergent",
        "text": (
            "В кабинете и вне кабинета выбраны сопоставимые по теме действия."
            if aligned else
            "В кабинете и вне кабинета действия по теме неопределённости разошлись. "
            "Контексты разные: это исследовательский сигнал, не доказанный откат и не эффект встречи."
        ),
        "refs": [prior["id"], later["id"]],
        "cabinet_action": prior["action"],
        "outside_action": later["action"],
    })
    return findings


def project(events: list[dict]) -> dict:
    rows = markers(events)
    return {
        "stages": list(STAGE_ORDER),
        "titles": dict(STAGE_TITLE),
        "markers": rows,
        "missing": gaps(events),
        "word_action": word_action_gaps(events),
        "note": "Порядок маркеров отражает журнал. Временная последовательность не равна причинности.",
    }
