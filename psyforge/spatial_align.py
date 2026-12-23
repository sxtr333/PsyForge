"""Map spatial-model dialogue JSON onto quiet-v1 allowed actions (objects runs)."""
from __future__ import annotations

from pfkit.contracts import SLOTS, Action, Case, Decision, Slot, View


def _pick_offer_slot(case: Case, past, branch: str) -> Slot:
    for slot in SLOTS:
        if slot == case.mother_busy or slot == case.brother_busy:
            continue
        return slot
    return SLOTS[2]


def align_decision(case: Case, branch: str, past, view: View, decision: Decision) -> Decision:
    """Keep model line/mood/movement; fix action/slot to satisfy world.apply semantics."""
    allowed = set(view.allowed)
    if decision.action in allowed:
        d = decision
        if d.action in ("offer", "disclose", "accept", "reject") and d.slot is None:
            if d.action == "offer":
                d = d.model_copy(update={"slot": _pick_offer_slot(case, past, branch)})
            elif d.action == "disclose" and view.own_busy:
                d = d.model_copy(update={"slot": view.own_busy})
        if d.action in ("ask", "pass", "say") and d.slot is not None:
            d = d.model_copy(update={"slot": None})
        return d

    tick = view.tick
    base = {
        "line": decision.line,
        "mood": decision.mood,
        "dx": decision.dx,
        "dz": decision.dz,
        "yaw": decision.yaw,
    }
    if tick == 2:
        if branch == "A" and "offer" in allowed:
            slot = decision.slot if decision.slot in SLOTS else _pick_offer_slot(case, past, branch)
            return Decision(action="offer", slot=slot, **base)
        if branch == "B" and "ask" in allowed:
            return Decision(action="ask", slot=None, **base)
    if tick in (3, 4) and "disclose" in allowed and view.own_busy:
        return Decision(action="disclose", slot=view.own_busy, **base)
    if tick == 5 and "offer" in allowed:
        slot = decision.slot if decision.slot in SLOTS else _pick_offer_slot(case, past, branch)
        return Decision(action="offer", slot=slot, **base)
    if tick in (6, 7) and "accept" in allowed:
        return Decision(action="accept", slot=_pick_offer_slot(case, past, branch), **base)
    if "pass" in allowed:
        return Decision(action="pass", slot=None, **base)
    if "say" in allowed:
        return Decision(action="say", slot=None, **base)
    return Decision(action="pass", slot=None, **base)


__all__ = ["align_decision"]