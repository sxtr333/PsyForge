"""Append-only operator record derived from committed episode history.

This is deliberately not a prompt builder. A character's consent-scoped
quoted memory is the separate `recall` event in the reducer.
"""
from __future__ import annotations

from typing import Iterable

# Stable category ids for APIs and tests.
CATEGORIES = (
    ("biographical", "Биографическая"),
    ("episodic", "Эпизодическая"),
    ("relationships", "Отношения с участниками"),
    ("learned_experience", "Полученный опыт"),
    ("stated_beliefs", "Сформулированные убеждения"),
    ("open_contradictions", "Открытые противоречия и расхождения"),
    ("promises", "Обещания и договорённости"),
    ("decision_consequences", "Последствия решений"),
)

# Older ledgers and UI copy may still refer to these ids.
LEGACY_CATEGORY_IDS = {
    "biography": "biographical",
    "episode": "episodic",
    "experience": "learned_experience",
    "beliefs": "stated_beliefs",
    "contradictions": "open_contradictions",
    "commitments": "promises",
    "consequences": "decision_consequences",
}

_UNCERTAINTY_ACTIONS = {"ask", "hold"}
_OUTSIDE_UNCERTAINTY_ACTIONS = {"contact", "wait", "abstain"}


def _outside_action_family(action: str | None) -> str | None:
    if action in {"contact"}:
        return "initiative"
    if action in {"wait", "abstain"}:
        return "delay"
    return None


def _reaction_action_family(action: str | None) -> str | None:
    if action == "ask":
        return "initiative"
    if action == "hold":
        return "delay"
    return None


def build(state: dict, previous: Iterable[dict] = ()) -> dict:
    categories = [{"id": key, "title": title, "entries": []} for key, title in CATEGORIES]
    entries = {row["id"]: row["entries"] for row in categories}
    activity: dict[str, list[dict]] = {}
    claim_tail: dict[tuple[str, str], str] = {}
    seen: set[str] = set()
    for chapter in (*previous, state):
        events = chapter.get("events", [])
        if not events:
            continue
        by_id = {row["id"]: row for row in events}
        chapter_id = chapter["chapter"]
        track_key = chapter.get("branch_id", chapter_id)

        def append(category: str, event: dict, title: str, *, text: str | None = None,
                   related: Iterable[str] = (), label: str = "Наблюдение в симуляции",
                   previous_ref: str | None = None, claim_key: str | None = None,
                   revisions: list[dict] | None = None) -> str | None:
            key = f"{track_key}:{event['id']}:{category}"
            if key in seen:
                return None
            seen.add(key)
            row = {
                "id": key, "title": title, "chapter": chapter_id, "branch": track_key,
                "event": event["id"], "text": event.get("line", "") if text is None else text,
                "origin": "OBSERVED", "authorship": event.get("source", "unknown"), "label": label,
                "related": list(dict.fromkeys(ref for ref in related if ref in by_id)),
                "previous": previous_ref, "revisions": list(revisions or ()),
            }
            if claim_key:
                row["claim_key"] = claim_key
            entries[category].append(row)
            if claim_key:
                prior = claim_tail.get((track_key, claim_key))
                if prior is not None and prior != key:
                    for item in entries[category]:
                        if item["id"] == prior:
                            item["revisions"] = [*item.get("revisions", ()), {
                                "event": event["id"], "superseded_by": key, "kept": True,
                            }]
                            row["previous"] = prior
                            break
                claim_tail[(track_key, claim_key)] = key
            return key

        def contradiction(event: dict, title: str, text: str, related: tuple[str, ...],
                          *, word_event: dict, action_event: dict) -> None:
            append("open_contradictions", event, title, text=text, related=related,
                   label="Слова и действие расходятся; последовательность не доказывает причину.",
                   previous_ref=f"{track_key}:{word_event['id']}:stated_beliefs"
                   if any(row["event"] == word_event["id"] for row in entries["stated_beliefs"])
                   else None)

        w1_reaction: dict[str, dict | None] = {}
        for event in events:
            action, kind = event.get("action"), event.get("type")
            phase = event.get("world_id")
            linked = event.get("cause_refs", ())
            actor = event.get("actor_id")
            if kind in {"world", "close", "return_entry", "return_declined"}:
                append("episodic", event, phase or "Эпизод", related=linked)
            if kind == "world" and phase == "W1" and str(action).startswith("world"):
                append("biographical", event, "Условия на старте сцены",
                       label="Постановка реконструкции, не подтверждённая биография участника.")
            if actor == "client" and action in {"opening", "note_lateness"}:
                append("biographical", event, "Собственные слова о себе и ситуации",
                       related=linked, label="Самоописание в сцене, не независимый факт.")
            if kind in {"answer", "observation_evaluation", "role_accepted", "feedback_declined"}:
                append("relationships", event, "Реакция в конкретном взаимодействии", related=linked)
            if kind == "recall" and event.get("quote") and event.get("memory_refs"):
                refs = event["memory_refs"]
                if all(ref in by_id for ref in refs) and event["quote"] == by_id[refs[0]].get("line"):
                    append("learned_experience", event, "Разрешённое возвращение к словам",
                           text=event["quote"], related=refs,
                           label="Цитата участника, не доказательство усвоения")
            if action in {"note_lateness", "hold", "ask"} and actor == "client":
                topic = "uncertainty" if action in _UNCERTAINTY_ACTIONS else f"voice:{action}"
                append("stated_beliefs", event, "Публично высказанная позиция", related=linked,
                       label="Слова в этой ситуации, не устойчивое убеждение",
                       claim_key=f"stated:{phase}:{topic}")
            if kind in {"decision", "outside_decision"} and actor == "client" and action in {
                "name_boundary", "propose_talk", "accept_time", "own_action", "request_support",
                *tuple(_OUTSIDE_UNCERTAINTY_ACTIONS),
            }:
                append("promises", event, "Намерение или условие",
                       label="Формулировка решения, не факт его исполнения", related=linked,
                       claim_key=f"decision:{phase}:{action}")
            if kind in {"receipt", "undelivered", "request_received", "request_undelivered", "talk_held",
                        "talk_missed"}:
                append("decision_consequences", event, "Зарегистрированное последствие", related=linked,
                       label="Механическое правило мира, не самостоятельный признак изменения")
            if phase == "W1" and action in {"ask", "hold"}:
                activity.setdefault(track_key, []).append(event)
                w1_reaction[track_key] = event
            if phase == "W2" and action in _OUTSIDE_UNCERTAINTY_ACTIONS:
                prior = w1_reaction.get(track_key) or (activity.get(track_key) or [None])[-1]
                if prior is not None:
                    word_family = _reaction_action_family(prior.get("action"))
                    act_family = _outside_action_family(action)
                    if word_family and act_family and word_family != act_family:
                        contradiction(
                            event, "Слова в кабинете и действие вне его расходятся",
                            f"На встрече ({prior['action']}): «{prior.get('line', '')}». "
                            f"Вне кабинета ({action}): «{event.get('line', '')}». "
                            "Контексты различаются; это не доказанный откат и не объяснение мотива.",
                            (prior["id"], event["id"]), word_event=prior, action_event=event,
                        )
                    elif prior.get("action") == "ask" and action == "wait":
                        contradiction(
                            event, "Запрос объяснения не сопровожден внешним обращением",
                            "В кабинете участник просил объяснение; вне кабинета выбрано ожидание без запроса.",
                            (prior["id"], event["id"]), word_event=prior, action_event=event,
                        )
            if action in {"seal_letter", "delete_letter"}:
                append("decision_consequences", event, "Распоряжение собственным листом",
                       label="Закрытое содержание не входит в эту память.", related=linked)
            if kind == "decline_memory":
                append("learned_experience", event, "Отказ от точной цитаты на новой встрече",
                       label="Запись о процедуре, не об отсутствии переживания.", related=linked)
    return {
        "categories": categories,
        "legacy_category_ids": LEGACY_CATEGORY_IDS,
        "scope": "Публичный журнал выбранной реконструкции. Старые формулировки сохраняются в цепочках "
                 "revision/previous; цитата для разговора отдельно зависит от согласия. "
                 "Обновление памяти не меняет веса Qwen.",
    }