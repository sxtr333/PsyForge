"""Two copies of one start. Same life event. Private memory only.

The constellation copy hears what a figure said aloud. It does not receive
the figure's hidden memory. The copy without a constellation keeps the
baseline memory. Neither outcome is a cure.
"""

from __future__ import annotations

import json
from pathlib import Path

from psyforge.pf6.field import REQUEST, simulate

SITUATION = "Сотрудник назвал две даты встречи. Ни одна ещё не подтверждена."
BASE_MEMORY = ["гнев, когда договорённость срывается"]


def _spoken_stop(events: list[dict]) -> str | None:
    for event in events:
        if event.get("role") == "Видение" and event.get("feel") == "недоверие":
            return event["line"]
    return None


def client_cycle(memory: list[str], situation: str) -> dict:
    """Same cycle as a figure: perception, memory, feeling, conflict, act, consequence."""
    heard_stop = any("Чувство: недоверие" in item for item in memory)
    if heard_stop:
        feel = "недоверие"
        conflict = "хочет закрыть вопрос сразу и помнит, что на поле пришлось встать"
        action = "уточнить"
        line = "Назову обе даты и спрошу, какая верна. Сам пока не решаю."
        consequence = "Вопрос передан. Ответ сотрудника неизвестен. Выздоровления здесь нет."
    else:
        feel = "гнев"
        conflict = None
        action = "настаивать"
        line = "Раз даты разные, меня опять ведут. Я требую одну ясную."
        consequence = "Давление высказано. Согласия нет. Прежняя реакция повторилась."
    return {
        "perception": situation,
        "memory": list(memory),
        "feel": feel,
        "conflict": conflict,
        "action": action,
        "line": line,
        "consequence": consequence,
    }


def build() -> dict:
    events = simulate()
    spoken = _spoken_stop(events)
    field_memory = list(BASE_MEMORY)
    if spoken:
        field_memory.append(spoken)
    plain = client_cycle(list(BASE_MEMORY), SITUATION)
    field = client_cycle(field_memory, SITUATION)
    return {
        "schema": "pf6.lives/1",
        "request": REQUEST,
        "situation": SITUATION,
        "same_event": True,
        "branches": [
            {
                "id": "field",
                "title": "После расстановки",
                "heard": spoken,
                "client": field,
            },
            {
                "id": "none",
                "title": "Без расстановки",
                "heard": None,
                "client": plain,
            },
        ],
    }


def write(path: Path) -> dict:
    payload = build()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload
