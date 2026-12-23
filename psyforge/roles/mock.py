"""Deterministic offline decisions for roles.mock."""
from __future__ import annotations

from pfkit.contracts import FIGURES, SLOTS, Action, Decision, Slot, View

_ASK_LINE = "Когда вы заняты?"
_PASS_LINE = "Пока послушаю."
_SAY_CLIENT = "Услышал ответы обоих."
_SAY_PSYCH = "Что вы хотите уточнить?"


def _disclosed_slots(view: View) -> set[Slot]:
    return {h.slot for h in view.history if h.action == "disclose" and h.slot}


def _was_asked(view: View) -> bool:
    return any(h.action == "ask" for h in view.history)


def _offers(view: View) -> list[Slot]:
    return [h.slot for h in view.history if h.action == "offer" and h.slot]


def _first_offer_slot(view: View) -> Slot | None:
    offers = _offers(view)
    return offers[0] if offers else None


def _final_offer_slot(view: View) -> Slot | None:
    offers = _offers(view)
    return offers[-1] if offers else None


def _pick_offer_slot(view: View) -> Slot:
    busy = _disclosed_slots(view)
    for slot in SLOTS:
        if slot not in busy:
            return slot
    return SLOTS[-1]


def _should_disclose(view: View) -> bool:
    if view.own_busy is None:
        return False
    if _was_asked(view):
        return True
    initial = _first_offer_slot(view)
    return initial is not None and initial == view.own_busy


def _movement(view: View, action: Action) -> tuple[float, float, float]:
    actor = view.actor
    if actor not in FIGURES:
        return 0.0, 0.0, 0.0
    poses = view.history[-1].poses
    idx = FIGURES.index(actor)
    cur = poses[idx]
    dx = {"mother": 0.2, "brother": -0.2}.get(actor, 0.0)
    if actor == "self" and action == "ask":
        yaw = -40.0
    elif actor == "self":
        yaw = 40.0
    elif actor == "mother":
        yaw = 60.0
    elif actor == "brother":
        yaw = -60.0
    else:
        yaw = cur.yaw
    return dx, 0.0, yaw


def _mood_for(action: Action) -> str:
    if action == "accept":
        return "радость"
    if action == "reject":
        return "напряжение"
    if action == "ask":
        return "интерес"
    return "ожидание"


def _line_for(action: Action, actor: str, slot: Slot | None, *, first_offer: bool) -> str:
    if action == "ask":
        return _ASK_LINE
    if action == "pass":
        return _PASS_LINE
    if action == "say":
        return _SAY_PSYCH if actor == "psych" else _SAY_CLIENT
    if action == "disclose" and slot:
        if actor == "mother":
            return f"В {slot} я занята."
        return f"Я занят в {slot}."
    if action == "offer" and slot:
        return f"Может, в {slot}?" if first_offer else f"Тогда в {slot}?"
    if action == "accept" and slot:
        return f"В {slot} мне подходит."
    if action == "reject":
        return "В это время я занят."
    return "Короткая реплика."


def mock(view: View) -> Decision:
    """Repeatable neutral mock rules; no network."""
    allowed = view.allowed
    actor = view.actor

    if len(allowed) == 1:
        action: Action = allowed[0]
    elif view.tick in (3, 4) and "disclose" in allowed:
        action = "disclose" if _should_disclose(view) else "pass"
    elif view.tick == 5 and "offer" in allowed:
        action = "offer"
    elif view.tick in (6, 7):
        final = _final_offer_slot(view)
        only_pass = allowed == ("pass",)
        if final is None or only_pass:
            action = "pass"
        elif view.own_busy == final:
            action = "reject" if "reject" in allowed else "pass"
        else:
            action = "accept" if "accept" in allowed else "pass"
    elif "offer" in allowed:
        action = "offer"
    elif "ask" in allowed:
        action = "ask"
    else:
        action = allowed[0]

    slot: Slot | None = None
    if action == "offer":
        slot = _pick_offer_slot(view)
    elif action == "disclose":
        slot = view.own_busy
    elif action in {"accept", "reject"}:
        slot = _final_offer_slot(view)
    elif action in {"ask", "pass", "say"}:
        slot = None

    offers_before = _offers(view)
    first_offer_turn = action == "offer" and not offers_before
    line = _line_for(action, actor, slot, first_offer=first_offer_turn)
    dx, dz, yaw = _movement(view, action)
    return Decision(
        action=action,
        slot=slot,
        line=line,
        mood=_mood_for(action),
        dx=dx,
        dz=dz,
        yaw=yaw,
    )