"""Structured hypothesis checks over branch tapes — observational, not causal."""
from __future__ import annotations

from typing import Iterable, Mapping, Sequence

_SIMULATOR_CONSEQUENCE_KINDS = frozenset({
    "receipt", "undelivered", "request_received", "request_undelivered", "talk_held", "talk_missed",
})
_MEMORY_KINDS = frozenset({"consent", "recall", "decline_memory"})
_MEETING_CLOSE = frozenset({"close_meeting", "finish", "end_return"})


def _client_events(events: Sequence[Mapping]) -> list[Mapping]:
    return [event for event in events if event.get("actor_id") in {"client", "participant"}]


def _after(events: Sequence[Mapping], anchor_id: str) -> list[Mapping]:
    seen = False
    tail = []
    for event in events:
        if event["id"] == anchor_id:
            seen = True
            continue
        if seen:
            tail.append(event)
    return tail if seen else []


def _match_action(event: Mapping, action: str | None, *, phase: str | None = None) -> bool:
    if action is not None and event.get("action") != action:
        return False
    if phase is not None and event.get("world_id") != phase:
        return False
    return True


def _find_meeting_close(events: Sequence[Mapping], after: str | None = None) -> Mapping | None:
    pool = _after(events, after) if after else events
    for event in reversed(pool):
        if event.get("action") in _MEETING_CLOSE:
            return event
    return None


def _simulator_rule_note(events: Sequence[Mapping], tail: Sequence[Mapping]) -> str | None:
    choice = next((e for e in tail if e.get("type") == "outside_decision"), None)
    if choice is None:
        return None
    consequence = next((e for e in tail if e.get("type") in _SIMULATOR_CONSEQUENCE_KINDS), None)
    if consequence is None:
        return None
    if choice.get("action") == "contact" and consequence.get("type") in {"receipt", "request_received"}:
        return ("Исход доставки запроса задан правилом симулятора для действия «contact»; "
                "не интерпретировать как самостоятельный признак изменения личности.")
    if choice.get("action") in {"wait", "abstain"} and consequence.get("type") in {"undelivered", "request_undelivered"}:
        return ("Отсутствие квитанции при «wait»/«abstain» следует из правила симулятора; "
                "не приписывать это встрече или памяти без отдельного вмешательства.")
    if consequence.get("type") in {"talk_held", "talk_missed"}:
        return "Посещение согласованной встречи кодируется отдельным правилом follow_through."
    return None


def check_branch(
    events: Sequence[Mapping],
    *,
    anchor_event_id: str,
    watched_action: str | None = None,
    watched_phase: str | None = None,
    control_events: Sequence[Mapping] | None = None,
    meeting_event_id: str | None = None,
) -> dict:
    """Answer structured checks about a post-anchor pattern without causal claims."""
    tail = _after(events, anchor_event_id)
    client_tail = _client_events(tail)
    matches = [event for event in client_tail
                 if _match_action(event, watched_action, phase=watched_phase)]
    first = matches[0] if matches else None
    later = matches[1:] if len(matches) > 1 else []
    other_world = [event for event in client_tail
                   if watched_action and event.get("action") == watched_action
                   and (watched_phase is None or event.get("world_id") != watched_phase)]

    repeats = len(matches) > 1 if watched_action else None
    persists_later = bool(later) if watched_action else None
    transfers = bool(other_world) if watched_action and watched_phase else None

    control_match = None
    if control_events is not None and watched_action:
        control_match = any(_match_action(event, watched_action, phase=watched_phase)
                            for event in _client_events(control_events))

    memory_refs = [event["id"] for event in events if event.get("type") in _MEMORY_KINDS]
    depends_on_memory = None
    if first:
        close = _find_meeting_close(events, meeting_event_id) or _find_meeting_close(events)
        if close and close.get("ordinal", 0) < first.get("ordinal", 0):
            depends_on_memory = any(
                event.get("type") in _MEMORY_KINDS
                for event in events
                if close["ordinal"] < event.get("ordinal", 0) < first["ordinal"]
            )
        else:
            depends_on_memory = False

    question_ids = {event["id"] for event in events if event.get("action") in {"question_a", "question_b", "custom_question"}}
    depends_on_prompt = None
    if first and question_ids:
        depends_on_prompt = any(event.get("ordinal", 0) < first.get("ordinal", 0) for event in events
                                if event["id"] in question_ids)

    rule_note = _simulator_rule_note(events, tail)
    explained_by_rule = rule_note is not None

    def pack(value, *, refs: list[str], note: str) -> dict:
        return {"value": value, "event_refs": refs, "note": note}

    caveat = "Последовательность событий не доказывает причинно-следственную связь."
    if explained_by_rule:
        caveat = f"{caveat} {rule_note}"

    return {
        "anchor": anchor_event_id,
        "watched_action": watched_action,
        "watched_phase": watched_phase,
        "checks": {
            "repeats": pack(repeats, refs=[event["id"] for event in matches], note=caveat),
            "persists_later": pack(persists_later, refs=[event["id"] for event in later], note=caveat),
            "transfers_to_new_situation": pack(transfers, refs=[event["id"] for event in other_world], note=caveat),
            "appears_in_control_branch": pack(
                control_match if control_events is not None else None,
                refs=[], note="Сравнение с контрольной веткой при одинаковом world_hash."),
            "depends_on_memory": pack(depends_on_memory, refs=memory_refs,
                                      note="Только если между встречей и действием был шаг памяти."),
            "depends_on_prompt_wording": pack(depends_on_prompt, refs=list(question_ids),
                                              note="Наличие вопроса в ленте не объясняет выбор участника."),
            "explained_by_simulator_rule": pack(explained_by_rule, refs=[event["id"] for event in tail
                                                                           if event.get("type") in _SIMULATOR_CONSEQUENCE_KINDS],
                                                note=rule_note or "Нет полного совпадения с известным правилом доставки."),
        },
        "caveat": caveat,
    }


def check_hypothesis(
    branch: Mapping,
    *,
    anchor_event_id: str,
    watched_action: str | None = None,
    watched_phase: str | None = None,
    control_branch: Mapping | None = None,
) -> dict:
    """Convenience wrapper using a branch state dict."""
    meeting = next((event["id"] for event in branch.get("events", ())
                    if event.get("world_id") == "W1" and event.get("action") in {"close_meeting", "finish"}), None)
    return check_branch(
        branch.get("events", ()), anchor_event_id=anchor_event_id,
        watched_action=watched_action, watched_phase=watched_phase,
        control_events=None if control_branch is None else control_branch.get("events", ()),
        meeting_event_id=meeting,
    )