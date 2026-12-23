"""Inner cycle of constellation figures.

A figure sees only names and places. It does not read another figure's feeling,
memory or conflict. Each step is perception, memory, feeling, conflict, impulse,
movement, then a change of its own state.
"""

from __future__ import annotations

import json
from pathlib import Path

REQUEST = "Что я делаю, когда уверен, что меня обманывают, и как это сказывается на других."

STEP = 0.42


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def _toward(origin: tuple[float, float], target: tuple[float, float], step: float) -> tuple[float, float]:
    gap = _dist(origin, target)
    if gap < 1e-6:
        return origin
    scale = min(step, gap) / gap
    return (origin[0] + (target[0] - origin[0]) * scale, origin[1] + (target[1] - origin[1]) * scale)


def visible_places(figures: dict[str, dict]) -> list[dict]:
    """What every figure is allowed to see: name and place only."""
    return [{"name": name, "x": body["x"], "z": body["z"]} for name, body in figures.items()]


DRAWN_TO = {
    "Видение": "Изначальный запрос",
    "Выздоровление": "Изначальный запрос",
}


def perceive(name: str, place: tuple[float, float], visible: list[dict]) -> dict | None:
    others = [item for item in visible if item["name"] != name]
    if not others:
        return None
    wanted = DRAWN_TO.get(name)
    chosen = next((item for item in others if item["name"] == wanted), None)
    if chosen is None:
        chosen = min(others, key=lambda item: _dist(place, (item["x"], item["z"])))
    gap = _dist(place, (chosen["x"], chosen["z"]))
    return {"who": chosen["name"], "distance": round(gap, 2), "x": chosen["x"], "z": chosen["z"]}


def feel(name: str, distance: float, memory: list[str]) -> str:
    if name == "Изначальный запрос":
        return "сжатие"
    if "недоверие" in memory:
        return "недоверие"
    if "своего места нет" in memory or "ещё страшно" in memory:
        return "ещё страшно"
    if name == "Видение":
        if distance >= 1.7:
            return "пусто"
        if distance >= 1.15:
            return "тянет"
        return "недоверие"
    if distance >= 1.55:
        return "онемение"
    return "ещё страшно"


def conflict_of(emotion: str, memory: list[str]) -> str | None:
    if emotion == "недоверие" and "тянет" in memory:
        return "тянет ближе и одновременно не может"
    if emotion == "ещё страшно" and "онемение" in memory:
        return "шаг уже сделан, своего места нет"
    return None


def impulse(emotion: str, conflict: str | None) -> str:
    if conflict or emotion in {"недоверие", "ещё страшно", "сжатие", "своего места нет"}:
        return "стоять"
    return "шаг"


def simulate(*, spread: float = 0.0) -> list[dict]:
    figures = {
        "Изначальный запрос": {"x": -0.15, "z": 1.15, "memory": [], "feel": "сжатие"},
        "Видение": {"x": 1.85 + spread, "z": 1.85, "memory": [], "feel": "пусто"},
        "Выздоровление": {"x": 2.2 + spread, "z": 0.15, "memory": [], "feel": "онемение"},
    }
    events = [{
        "id": 1, "wave": 1, "actor": "world", "action": "open",
        "line": "Запрос произнесён. Фигуры видят только места друг друга и меняют своё состояние сами.",
        "start_ms": 0, "end_ms": 5000,
    }]
    events[0]["figures"] = {
        name: {"x": body["x"], "z": body["z"], "look": DRAWN_TO.get(name, "Видение")}
        for name, body in figures.items()
    }
    events[0]["state"] = {
        name: {"feel": body["feel"], "memory": [], "conflict": None}
        for name, body in figures.items()
    }
    clock = 5000
    for _ in range(8):
        seen = visible_places(figures)
        updates = {}
        for name, body in figures.items():
            sight = perceive(name, (body["x"], body["z"]), seen)
            if sight is None:
                continue
            emotion = feel(name, sight["distance"], body["memory"])
            found = conflict_of(emotion, body["memory"])
            move = impulse(emotion, found)
            place = (body["x"], body["z"])
            if move == "шаг":
                place = _toward(place, (sight["x"], sight["z"]), STEP)
            updates[name] = {
                "x": round(place[0], 3), "z": round(place[1], 3),
                "feel": emotion, "sight": sight, "conflict": found, "impulse": move,
                "memory": body["memory"] + [emotion],
            }
        moved = [name for name in ("Видение", "Выздоровление", "Изначальный запрос")
                 if (updates[name]["x"], updates[name]["z"]) != (figures[name]["x"], figures[name]["z"])
                 or updates[name]["feel"] != figures[name]["feel"]]
        if not moved:
            break
        for name, nxt in updates.items():
            figures[name] = nxt
        snapshot = {
            name: {"x": body["x"], "z": body["z"], "look": body["sight"]["who"]}
            for name, body in figures.items()
        }
        public_state = {
            name: {"feel": body["feel"], "memory": list(body["memory"]), "conflict": body.get("conflict")}
            for name, body in figures.items()
        }
        for speaker in moved:
            state = figures[speaker]
            sight = state["sight"]
            line = (
                f"Вижу «{sight['who']}» в {sight['distance']} м. "
                f"Чувство: {state['feel']}. "
                + (f"Конфликт: {state['conflict']}. " if state["conflict"] else "")
                + ("Стою." if state["impulse"] == "стоять" else "Шагаю ближе.")
            )
            clock_end = clock + 7000
            events.append({
                "id": len(events) + 1,
                "wave": 1,
                "actor": "representative",
                "action": "move" if state["impulse"] == "шаг" else "observe",
                "role": speaker,
                "feel": state["feel"],
                "line": line,
                "figures": snapshot,
                "approach": _bands(),
                "state": public_state,
                "start_ms": clock,
                "end_ms": clock_end,
            })
            clock = clock_end
        if all(figures[name]["impulse"] == "стоять" for name in ("Видение", "Выздоровление")):
            break
    return events


def _bands() -> dict:
    return {
        "Видение": {
            "toward": "Изначальный запрос",
            "bands": [
                {"min": 1.7, "feel": "пусто"},
                {"min": 1.15, "feel": "тянет"},
                {"min": 0.0, "feel": "недоверие"},
            ],
        },
        "Выздоровление": {
            "toward": "Изначальный запрос",
            "bands": [
                {"min": 1.55, "feel": "онемение"},
                {"min": 0.0, "feel": "ещё страшно"},
            ],
        },
    }


def scene() -> dict:
    return {
        "origin": "constellation",
        "request": REQUEST,
        "seed": 61001,
        "arm": "S",
        "state": "complete",
        "summary": {"spatial": True, "engine": "inner-cycle"},
        "events": simulate(),
    }


def write_scene(path: Path) -> dict:
    payload = scene()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload
