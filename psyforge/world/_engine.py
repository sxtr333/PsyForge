"""World engine: case, observations, turn acceptance, movement."""
from __future__ import annotations

import hashlib
import math
import re

from pfkit.contracts import (
    SLOTS,
    Action,
    Branch,
    Case,
    Decision,
    FIGURES,
    ORDER,
    Pose,
    Positions,
    Public,
    Record,
    Slot,
    View,
)

_INTRO_LINES: tuple[tuple[str, str], ...] = (
    ("client", "Хочу договориться о часе тишины для учёбы."),
    ("psych", "Давайте обсудим планы на вечер."),
)

_START_RAW: tuple[tuple[float, float, float], ...] = (
    (-2.2, -0.6, 65.0),
    (0.0, 0.6, 0.0),
    (2.2, -0.6, -65.0),
)

_CANONICAL_ASK = "Когда вы заняты?"
_CANONICAL_PASS = "Пока послушаю."

_SENTENCE_END = re.compile(r"[.!?]")


class WorldError(ValueError):
    """Invalid branch, timeline, or observation request."""


def _start_positions() -> Positions:
    return tuple(
        Pose(x=x, z=z, yaw=yaw, mood="ожидание") for x, z, yaw in _START_RAW
    )


def _busy_from_seed(seed: int) -> tuple[Slot, Slot]:
    digest = hashlib.sha256(f"quiet-v1/{seed}".encode()).digest()
    return SLOTS[digest[0] % 4], SLOTS[digest[1] % 4]


def make_case(seed: int) -> Case:
    mother_busy, brother_busy = _busy_from_seed(seed)
    return Case(
        case_id=f"quiet-{seed}",
        seed=seed,
        mother_busy=mother_busy,
        brother_busy=brother_busy,
        start=_start_positions(),
    )


def _validate_past(case: Case, branch: Branch, past: tuple[Record, ...]) -> int:
    if len(past) > 10:
        raise WorldError("past longer than ten turns")
    for i, rec in enumerate(past):
        if rec.branch != branch:
            raise WorldError("branch mismatch in past")
        pub = rec.public
        if pub.tick != i:
            raise WorldError("tick sequence broken")
        if pub.actor != ORDER[i]:
            raise WorldError("actor order broken")
        if i == 0 and pub.poses != case.start:
            raise WorldError("opening poses mismatch")
    return len(past)


def _poses_after(past: tuple[Record, ...], case: Case) -> Positions:
    if not past:
        return case.start
    return past[-1].public.poses


def _final_offer_slot(past: tuple[Record, ...]) -> Slot | None:
    for rec in past:
        if rec.public.tick == 5 and rec.public.action == "offer":
            return rec.public.slot
    return None


def _own_busy(case: Case, actor: str) -> Slot | None:
    if actor == "mother":
        return case.mother_busy
    if actor == "brother":
        return case.brother_busy
    return None


def _allowed_actions(
    case: Case, branch: Branch, tick: int, past: tuple[Record, ...]
) -> tuple[Action, ...]:
    if tick == 2:
        return ("offer",) if branch == "A" else ("ask",)
    if tick in (3, 4):
        return ("disclose", "pass")
    if tick == 5:
        return ("offer",)
    if tick in (6, 7):
        if _final_offer_slot(past) is None:
            return ("pass",)
        return ("accept", "reject", "pass")
    if tick in (8, 9):
        return ("say",)
    raise WorldError("no actions for tick")


def _memory(past: tuple[Record, ...], actor: str) -> tuple[str, ...]:
    lines: list[str] = []
    for rec in past:
        if rec.public.actor == actor:
            lines.append(rec.public.line)
    return tuple(lines[-2:])


def observe(case: Case, branch: Branch, past: tuple[Record, ...]) -> View:
    tick = _validate_past(case, branch, past)
    if tick >= 10:
        raise WorldError("scenario complete")
    if tick < 2:
        raise WorldError("observe after opening only")
    actor = ORDER[tick]
    history = tuple(r.public for r in past)
    return View(
        tick=tick,
        actor=actor,
        own_busy=_own_busy(case, actor),
        allowed=_allowed_actions(case, branch, tick, past),
        history=history,
        memory=_memory(past, actor),
    )


def opening(case: Case, branch: Branch) -> tuple[Record, Record]:
    poses = case.start
    out: list[Record] = []
    for tick, (actor, line) in enumerate(_INTRO_LINES):
        decision = Decision(
            action="say",
            slot=None,
            line=line,
            mood="ожидание",
            dx=0.0,
            dz=0.0,
            yaw=0.0,
        )
        public = Public(
            tick=tick,
            actor=actor,
            action="say",
            slot=None,
            line=line,
            poses=poses,
        )
        out.append(
            Record(branch=branch, public=public, raw=decision, source="intro", flags=())
        )
    return out[0], out[1]


def _offer_line(tick: int, slot: Slot) -> str:
    if tick == 2:
        return f"Может, в {slot}?"
    return f"Тогда в {slot}?"


def _public_line(
    tick: int, actor: str, action: Action, slot: Slot | None, raw_line: str
) -> str:
    if action == "ask":
        return _CANONICAL_ASK
    if action == "pass":
        return _CANONICAL_PASS
    if action == "offer" and slot:
        return _offer_line(tick, slot)
    if action == "disclose" and slot:
        if actor == "mother":
            return f"В {slot} я занята."
        return f"Я занят в {slot}."
    if action == "accept" and slot:
        if actor == "brother":
            return "Мне тоже подходит."
        return f"В {slot} мне подходит."
    if action == "reject":
        return "В это время я занят."
    if action == "say":
        return _first_sentence(raw_line)
    return raw_line


def _first_sentence(line: str) -> str:
    line = line.strip()
    if not line:
        return line
    m = _SENTENCE_END.search(line)
    if m is None:
        return line
    return line[: m.end()].strip()


def _decision_semantic_ok(
    case: Case,
    branch: Branch,
    tick: int,
    past: tuple[Record, ...],
    actor: str,
    decision: Decision,
) -> bool:
    allowed = set(_allowed_actions(case, branch, tick, past))
    if decision.action not in allowed:
        return False
    if decision.action in {"offer", "disclose", "accept", "reject"}:
        if decision.slot is None:
            return False
    if decision.action in {"ask", "pass", "say"}:
        if decision.slot is not None:
            return False
    if tick == 2 and branch == "A" and decision.action != "offer":
        return False
    if tick == 2 and branch == "B" and decision.action != "ask":
        return False
    if decision.action == "disclose":
        busy = _own_busy(case, actor)
        if decision.slot != busy:
            return False
    final = _final_offer_slot(past)
    if tick in (6, 7):
        if final is None and decision.action != "pass":
            return False
        if decision.action in {"accept", "reject"}:
            if decision.slot != final:
                return False
            busy = _own_busy(case, actor)
            if decision.action == "accept" and decision.slot == busy:
                return False
    if tick == 5 and decision.action == "offer":
        if decision.slot not in SLOTS:
            return False
    return True


def _dist_point_segment(
    px: float, pz: float, x1: float, z1: float, x2: float, z2: float
) -> float:
    dx, dz = x2 - x1, z2 - z1
    len_sq = dx * dx + dz * dz
    if len_sq <= 1e-12:
        return math.hypot(px - x1, pz - z1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (pz - z1) * dz) / len_sq))
    proj_x = x1 + t * dx
    proj_z = z1 + t * dz
    return math.hypot(px - proj_x, pz - proj_z)


def _apply_movement(
    poses: Positions, actor: str, decision: Decision
) -> tuple[Positions, bool]:
    if actor not in FIGURES:
        return poses, False
    idx = FIGURES.index(actor)
    cur = poses[idx]
    dx, dz = decision.dx, decision.dz
    nx, nz = cur.x + dx, cur.z + dz
    blocked = False
    if math.hypot(dx, dz) > 0.6 + 1e-9:
        blocked = True
        nx, nz = cur.x, cur.z
    elif not (-3 <= nx <= 3 and -2 <= nz <= 1.5):
        blocked = True
        nx, nz = cur.x, cur.z
    else:
        x1, z1 = cur.x, cur.z
        x2, z2 = nx, nz
        for j, other in enumerate(poses):
            if j == idx:
                continue
            if _dist_point_segment(other.x, other.z, x1, z1, x2, z2) < 1.0 - 1e-9:
                blocked = True
                nx, nz = cur.x, cur.z
                break
    new_pose = Pose(x=nx, z=nz, yaw=decision.yaw, mood=decision.mood)
    new_poses = poses[:idx] + (new_pose,) + poses[idx + 1 :]
    return new_poses, blocked


def apply(
    case: Case,
    branch: Branch,
    past: tuple[Record, ...],
    decision: Decision,
    source: str,
    flags: tuple[str, ...] = (),
) -> Record:
    tick = _validate_past(case, branch, past)
    if tick >= 10:
        raise WorldError("scenario complete")
    actor = ORDER[tick]
    poses = _poses_after(past, case)
    out_flags: list[str] = list(flags)
    use_fallback = source == "fallback"
    semantic_ok = _decision_semantic_ok(case, branch, tick, past, actor, decision)
    if not semantic_ok:
        use_fallback = True
        if "invalid_action" not in out_flags:
            out_flags.append("invalid_action")

    if use_fallback:
        public_action: Action = "pass"
        public_slot = None
        public_line = _CANONICAL_PASS
        record_source = "fallback"
    else:
        public_action = decision.action
        public_slot = decision.slot
        public_line = _public_line(tick, actor, public_action, public_slot, decision.line)
        record_source = source

    new_poses, move_blocked = _apply_movement(poses, actor, decision)
    if move_blocked and "move_blocked" not in out_flags:
        out_flags.append("move_blocked")

    public = Public(
        tick=tick,
        actor=actor,
        action=public_action,
        slot=public_slot,
        line=public_line,
        poses=new_poses,
    )
    return Record(
        branch=branch,
        public=public,
        raw=decision,
        source=record_source,
        flags=tuple(out_flags),
    )