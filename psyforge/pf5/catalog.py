"""Offline catalog for the PF5 reference UI and the authored workshop.

``load_case()`` exposes the full reference material for display only. Model
callers must use ``role_prompt_projection()`` for their static case context;
visible scene state, actions and consented memories come from the live branch.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


_PROJECT_ROOT = Path(__file__).absolute().parents[2].resolve()

DOCUMENTED = "DOCUMENTED"
INTERPRETATION = "INTERPRETATION"
SYNTHETIC = "SYNTHETIC"
OBSERVED = "OBSERVED"
UNKNOWN = "UNKNOWN"

_DOCUMENT_KINDS = {
    "история": DOCUMENTED,
    "воспоминание": DOCUMENTED,
    "самоотчёт": DOCUMENTED,
    "условия лечения": DOCUMENTED,
    "наблюдение": OBSERVED,
    "оценка авторов": INTERPRETATION,
    "интерпретация": INTERPRETATION,
}

# UI categories take literal extracts from individual cards. Repeating a
# citation across categories does not make it independent evidence.
_BASELINE_CITATIONS = {
    "biography": ("D01",),
    "family": ("D02", "D12", "D15"),
    "past": ("D02", "D03", "D04"),
    "parents": ("D02", "D06", "D12"),
    "beliefs": ("D07", "D13"),
    "contradictions": ("D10", "D14"),
    "responsibility": ("D03",),
    "others": ("D05", "D13"),
    "self": ("D11", "D14"),
    "emotions": ("D05", "D08", "D11"),
    "conflict": ("D05", "D13"),
    "therapy": ("D05", "D07", "D08", "D09"),
    "motivation": ("D10", "D14"),
    "resources": ("D07", "D09", "D13"),
}

# Only text actually written for the workshop belongs in the T0 personality.
# In particular, the first authored move is not a known response before play.
_T0_PROFILE_EXCERPTS = {
    "biography": "Взрослый участник обязательного лечения в закрытом отделении.",
    "self": "Хочет сам решать, что готов обсуждать.",
    "emotions": "Болезненно воспринимает нарушение договорённостей.",
    "conflict": "Может возражать, замолчать или отказаться.",
}
_T0_UNKNOWN_TOPICS = {
    "biography": "точный возраст и дата на старте реконструкции",
    "family": "состав семьи и контакты на момент T0",
    "past": "какие воспоминания доступны в этой встрече до согласия их обсудить",
    "parents": "собирается ли участник говорить об отношениях с родителями",
    "beliefs": "устойчивые убеждения и причина задержки",
    "contradictions": "есть ли противоречие между словами и действиями на T0; поздние сообщения относятся к разным периодам",
    "responsibility": "как участник оценивает свою ответственность на T0",
    "others": "что он думает о ведущей в этот момент",
    "self": "его собственное описание себя на T0",
    "emotions": "какое чувство участник назовёт в этой встрече",
    "conflict": "какой следующий ход участник выберет",
    "therapy": "даст ли участник согласие на упражнение",
    "motivation": "его мотив участия в этой встрече",
    "resources": "на что участник сможет и захочет опереться здесь",
}
_DOCUMENT_GAPS = {
    "conflict": (0, 1),
    "parents": (2,),
    "therapy": (3,),
}

_ROLE_PROMPT_FIELDS = {
    "client": ("profile", "request"),
    "guide": ("request",),
    "representative": (),
    "staff": (),
}


def _read_source(filename: str) -> dict[str, Any]:
    path = (_PROJECT_ROOT / "PF5" / "data" / filename).resolve(strict=True)
    if not path.is_relative_to(_PROJECT_ROOT):
        raise ValueError(f"PF5 source leaves project: {filename}")
    with path.open(encoding="utf-8") as source:
        data = json.load(source)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid PF5 source: {filename}")
    return data


def load_document() -> dict[str, Any]:
    """Return a fresh copy of the reference-only document and its 15 cards."""
    document = _read_source("document.json")
    if (document.get("schema"), document.get("case_id")) != ("pf5.document/1", "P-01"):
        raise ValueError("Invalid PF5 document version")
    cards = document.get("items")
    expected = [f"D{i:02}" for i in range(1, 16)]
    if not isinstance(cards, list) or [
        c.get("id") if isinstance(c, dict) else None for c in cards
    ] != expected:
        raise ValueError("Invalid PF5 document card IDs")
    for card in cards:
        if card.get("kind") not in _DOCUMENT_KINDS:
            raise ValueError(f"Unknown PF5 document source kind: {card['id']}")
    return document


def load_workshop() -> dict[str, Any]:
    """Return fresh authored metadata and six chapter drafts for the UI."""
    workshop = _read_source("workshop.json")
    if (workshop.get("schema"), workshop.get("case_id")) != ("pf5.workshop/1", "P-01-LAB"):
        raise ValueError("Invalid PF5 workshop version")
    return workshop


def role_prompt_projection(role: str, *, request_agreed: bool = False) -> dict[str, str]:
    """Project static authored fields by role; accept no branch or case data.

    The client gets the authored profile and request. The guide gets only
    the authored request, and only if the caller confirms it was agreed.
    A representative and a ward staff member get no static case fields.
    The calling protocol provides the role's visible current inputs separately.
    """
    if not isinstance(role, str) or role not in _ROLE_PROMPT_FIELDS:
        raise ValueError("Unknown PF5 prompt role")
    if type(request_agreed) is not bool:
        raise ValueError("PF5 request consent must be a boolean")
    fields = _ROLE_PROMPT_FIELDS[role]
    if not fields or (role == "guide" and not request_agreed):
        return {}
    workshop = load_workshop()
    result: dict[str, str] = {}
    for key in fields:
        text = workshop.get(key)
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Missing authored PF5 prompt field: {key}")
        result[key] = text
    return result


def _historical(card: dict[str, Any]) -> dict[str, Any]:
    return {
        "provenance": _DOCUMENT_KINDS[card["kind"]],
        "scope": "historical",
        "period": card["period"],
        "citation_ids": [card["id"]],
        "source": "P-01",
        "source_kind": card["kind"],
    }


def _t0(provenance: str) -> dict[str, Any]:
    return {
        "provenance": provenance,
        "scope": "t0",
        "period": "T0 · начало реконструкции",
        "citation_ids": [],
        "source": "P-01-LAB" if provenance == SYNTHETIC else None,
    }


def _baseline(
    cards: dict[str, dict[str, Any]], document: dict[str, Any], workshop: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    result = {}
    for category, ids in _BASELINE_CITATIONS.items():
        claims = [
            {"id": f"B-{category}-{cid}", "text": cards[cid]["text"], **_historical(cards[cid])}
            for cid in ids
        ]
        for index in _DOCUMENT_GAPS.get(category, ()):
            topic = document["unknown"][index]
            claims.append({
                "id": f"B-{category}-unreported-{index + 1}",
                "text": f"В статье не указано: {topic[0].lower()}{topic[1:]}.",
                "provenance": UNKNOWN,
                "scope": "historical",
                "period": "Публикация · граница сведений",
                "citation_ids": [],
                "source": "P-01",
                "source_ref": f"unknown/{index}",
            })
        if category in _T0_PROFILE_EXCERPTS:
            excerpt = _T0_PROFILE_EXCERPTS[category]
            if excerpt not in workshop["profile"]:
                raise ValueError(f"PF5 T0 excerpt no longer matches profile: {category}")
            claims.append({
                "id": f"B-{category}-profile",
                "text": excerpt,
                "source_ref": "profile",
                **_t0(SYNTHETIC),
            })
        if category == "motivation":
            claims.append({
                "id": "B-motivation-request",
                "text": workshop["request"],
                "source_ref": "request",
                "source_kind": "авторская рабочая формулировка",
                **_t0(SYNTHETIC),
            })
        claims.append({
            "id": f"B-{category}-unknown",
            "text": f"На T0 неизвестно: {_T0_UNKNOWN_TOPICS[category]}.",
            **_t0(UNKNOWN),
        })
        result[category] = claims
    return result


def _family(cards: dict[str, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    def origin(cid: str) -> dict[str, Any]:
        fields = _historical(cards[cid])
        fields["origin"] = fields.pop("provenance")
        return fields

    return {
        "nodes": [
            {"id": "F-client", "label": "Участник", **origin("D01")},
            {"id": "F-father", "label": "Отец", **origin("D02")},
            {"id": "F-mother", "label": "Мать", **origin("D02")},
            {"id": "F-family-followup", "label": "Семья (упомянута авторами)", **origin("D15")},
        ],
        "edges": [
            {
                "id": "F-edge-father-childhood",
                "from": "F-father",
                "to": "F-client",
                "label": "Побои со стороны отца — по рассказу участника",
                **origin("D02"),
            },
            {
                "id": "F-edge-mother-childhood",
                "from": "F-mother",
                "to": "F-client",
                "label": "Мать пыталась защитить сына — по рассказу участника",
                **origin("D02"),
            },
            {
                "id": "F-edge-father-letter",
                "from": "F-client",
                "to": "F-father",
                "label": "Письмо отцу; отправка в карточке не указана",
                **origin("D11"),
            },
            {
                "id": "F-edge-mother-interpretation",
                "from": "F-client",
                "to": "F-mother",
                "label": "Близость и самостоятельность — тема обсуждения в терапии",
                **origin("D12"),
            },
            {
                "id": "F-edge-family-followup",
                "from": "F-client",
                "to": "F-family-followup",
                "label": "Семья упомянута авторами при наблюдении после лечения",
                **origin("D15"),
            },
        ],
    }


def load_case() -> dict[str, Any]:
    """Return a fresh JSON-safe catalog: document, workshop, baseline, family.

    ``historical`` means reported by the publication, not that it is already
    known in the reconstruction. T0 claims are authored material or unknown.
    A citation ID always resolves to ``document["items"]``; an empty list
    means there is no document citation for that claim.
    """
    document = load_document()
    workshop = load_workshop()
    cards = {card["id"]: card for card in document["items"]}
    return {
        "document": document,
        "workshop": workshop,
        "baseline": _baseline(cards, document, workshop),
        "family": _family(cards),
    }
