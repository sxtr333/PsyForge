"""Navigable map of the client: mastery branch and documented origin."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "PF5" / "data"


def _read(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def build_map() -> dict:
    document = _read("document.json")
    workshop = _read("workshop.json")
    cards = {item["id"]: item for item in document["items"]}

    def card(ids: list[str]) -> list[dict]:
        return [
            {
                "id": cards[i]["id"],
                "kind": cards[i]["kind"],
                "period": cards[i]["period"],
                "text": cards[i]["text"],
            }
            for i in ids
        ]

    mastery = [
        {
            "id": "m1",
            "title": "Гнев, когда договорённость срывается",
            "does": "Опоздание терапевта вызывает сильный гнев. Они разбирают реакцию.",
            "learns": "Заметить, что гнев вспыхивает не только из-за этой минуты.",
            "how": "Связывает вспышку с непредсказуемым отцом, который возвращался поздно.",
            "cards": card(["D05", "D06"]),
        },
        {
            "id": "m2",
            "title": "Стоп, когда теряет контроль",
            "does": "Отказывается от части упражнений. Терапевт откладывает их.",
            "learns": "Назвать остановку и остаться в работе, а не выйти из неё.",
            "how": "Позже договариваются о пробе и сигнале остановки.",
            "cards": card(["D07", "D09"]),
        },
        {
            "id": "m3",
            "title": "Отказ, после которого хочется всё бросить",
            "does": "После отказа в выходе за пределы клиники хочет прекратить лечение.",
            "learns": "Не обрывать контакт в момент отказа.",
            "how": "Кризис проходит, лечение продолжается. Это наблюдение, не гарантия.",
            "cards": card(["D08"]),
        },
        {
            "id": "m4",
            "title": "Сомнение, человек неискренен",
            "does": "Сомневается в новом наставнике.",
            "learns": "Сначала договориться о разговоре, а не решать за другого.",
            "how": "Сам назначает разговор. Это один поздний эпизод.",
            "cards": card(["D13"]),
        },
        {
            "id": "m5",
            "title": "Гнев и дом, где другим безопасно",
            "does": "В письме отцу описывает гнев и желание безопасного дома для своей семьи.",
            "learns": "Назвать гнев и отдельно назвать, чего хочет для близких.",
            "how": "Это его текст в письме, не вывод терапевта.",
            "cards": card(["D11"]),
        },
        {
            "id": "m6",
            "title": "На поле сейчас",
            "does": "Видение подходит и останавливается. Выздоровление делает шаг и не находит места.",
            "learns": "Увидеть, где освоение ещё не держится: ближе страшно, своего места нет.",
            "how": "Смотреть расстановку. Улучшение не заложено.",
            "cards": [],
            "opens_field": True,
        },
    ]
    origin = [
        {
            "id": "o1",
            "title": "Кто это",
            "text": cards["D01"]["text"],
            "cards": card(["D01"]),
        },
        {
            "id": "o2",
            "title": "Отец и мать",
            "text": cards["D02"]["text"],
            "cards": card(["D02", "D12"]),
        },
        {
            "id": "o3",
            "title": "Ответственность за вред",
            "text": cards["D03"]["text"],
            "cards": card(["D03"]),
        },
        {
            "id": "o4",
            "title": "Позже: работа и семья",
            "text": cards["D15"]["text"],
            "cards": card(["D14", "D15"]),
        },
    ]
    nodes = []
    edges = []
    nodes.append({
        "id": "request",
        "branch": "request",
        "title": "Запрос",
        "x": 280,
        "y": 36,
        "does": workshop["request"],
        "learns": "Вся ветка освоения держится на этой фразе.",
        "how": "Фраза авторская, для лаборатории. Не цитата из статьи.",
        "cards": [],
    })
    for index, node in enumerate(mastery):
        node = dict(node)
        node["branch"] = "mastery"
        node["x"] = 40
        node["y"] = 180 + index * 168
        nodes.append(node)
        edges.append(["request" if index == 0 else mastery[index - 1]["id"], node["id"]])
    for index, node in enumerate(origin):
        node = dict(node)
        node["branch"] = "origin"
        node["x"] = 560
        node["y"] = 180 + index * 168
        node["does"] = node.pop("text")
        node["learns"] = "Это основание карты, не шаг освоения."
        node["how"] = node["cards"][0]["kind"] + " · " + node["cards"][0]["period"]
        nodes.append(node)
        edges.append(["request" if index == 0 else origin[index - 1]["id"], node["id"]])
    return {
        "schema": "pf6.client-map/1",
        "client": document["name"],
        "request": workshop["request"],
        "branches": [
            {"id": "mastery", "title": "Что он осваивает", "node_ids": [n["id"] for n in mastery]},
            {"id": "origin", "title": "Откуда", "node_ids": [n["id"] for n in origin]},
        ],
        "nodes": nodes,
        "edges": edges,
    }
