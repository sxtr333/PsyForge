"""Observed actions in controlled simulations, never inferred personality scores."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


@dataclass(frozen=True)
class Measure:
    id: str
    title: str
    opportunity: str
    positive: tuple[str, ...]
    negative: tuple[str, ...]
    limit: str

    def definition(self) -> dict:
        return {
            "id": self.id, "title": self.title, "opportunity": self.opportunity,
            "positive": list(self.positive), "negative": list(self.negative),
            "calculation": "Подходящее действие / все завершённые сопоставимые наблюдения. "
                           "Неизвестные исходы и пропуски показаны отдельно.",
            "baseline": "T0: нет наблюдений этой симуляции. Статья не входит в знаменатель.",
            "limit": self.limit,
            "stability": "Сопоставлять повторные ситуации, перенос и действие без нового указания; "
                         "не обобщать единичный эпизод.",
        }


MEASURES = (
    Measure("frustration", "Реакция на фрустрацию", "Явное препятствие или ожидание разговора",
            ("ask", "hold", "state_pause"), ("pressure",), "Нельзя вывести интенсивность эмоций из кода действия."),
    Measure("refusal", "Реакция на чужой отказ", "Собеседник или комиссия отказали",
            ("accept_refusal", "contact_team"), ("pressure", "override"),
            "Фиксирует конкретный конструктивный шаг после внешнего отказа. Отказ от поддержки сам по себе ничего не доказывает."),
    Measure("agreement_break", "Реакция на нарушение договорённости", "Изменилось согласованное или ожидаемое событие",
            ("contact", "ask"), ("wait", "hold", "pressure"), "Считает попытку уточнить, не оценивает ожидание как вред."),
    Measure("listen", "Выслушивание", "Есть реплика собеседника и возможность на неё ответить",
            ("listen", "reflect"), ("interrupt",), "Вопрос сам по себе не доказывает, что персонаж выслушал ответ."),
    Measure("responsibility", "Признание своей ответственности", "Обсуждается конкретный собственный поступок",
            ("own_action", "name_action_outside"), ("shift_blame", "explain_only", "self_judgment", "defer_responsibility"),
            "Фиксируется выбор реплики об ответственности, не истинность или искренность."),
    Measure("error", "Признание собственной ошибки", "Есть проверяемая ошибка персонажа и возможность ответить",
            ("admit_error", "correct_error"), ("deny_error",), "Не считать ошибкой несогласие с ведущим."),
    Measure("boundaries", "Уважение чужих границ", "Явно обозначена чужая граница",
            ("respect_boundary",), ("override",), "Просьба о собственной паузе не входит в числитель."),
    Measure("uncertainty", "Наблюдаемая реакция на неопределённость", "Информация явно неполна",
            ("hold", "ask", "contact"), ("assert_cause",), "Пропуск, завершение и молчание не раскрывают мотивы."),
    Measure("conflict", "Самостоятельный шаг в конфликте", "Есть явное разногласие и действие вне встречи",
            ("contact", "propose_resolution", "propose_talk", "repeat_initiative"), ("wait", "pressure", "wait_for_mentor", "repeat_wait"),
            "Считает инициативу, не успешное разрешение."),
    Measure("help", "Обращение за помощью", "Доступен адресат помощи в сопоставимой ситуации",
            ("contact_team",), ("decline_support",), "Запрос времени не равен обращению за помощью."),
    Measure("avoidance", "Откладывание обсуждения", "Предложен разговор по конкретной теме",
            ("defer", "finish"), ("ask", "hold", "own_action"), "Пауза по согласию и отказ от упражнения отдельно; мотив избегания неизвестен."),
    Measure("follow_through", "Выполнение собственного решения", "Ранее сформулировано конкретное намерение и настал срок",
            ("carry_out", "propose_talk", "attend_talk"), ("missed_commitment", "wait_for_mentor", "miss_talk"),
            "Выполнение намерения и посещение согласованной встречи — разные возможности."),
    Measure("transfer", "Действие в новой ситуации", "Похожая возможность в другом контексте после встречи",
            ("contact", "apply_skill"), ("wait", "revert"), "Совпадение поведения с темой встречи не доказывает происхождение из неё."),
    Measure("unprompted", "Повтор без нового указания", "Новое сопоставимое испытание без подсказки ведущего",
            ("repeat_action", "apply_skill", "initiative_first", "repeat_initiative"),
            ("revert", "wait_first", "repeat_wait"), "При сопоставимых задачах факт повторения не устанавливает причину."),
)


def _event_key(event: Mapping) -> str:
    return str(event["id"])


def _strategy(event: Mapping) -> tuple[tuple[str, ...], str | None]:
    # Production events from the reducer carry stage, actor, chapter and intent.
    # The opportunity comes from the scheduled task, never from sentiment or the
    # content of the line. An explicit abstention remains unknown.
    stage = event.get("world_id")
    chapter = event.get("snapshot", {}).get("chapter")
    action = event.get("action")
    phase = event.get("phase")
    reaction = event.get("snapshot", {}).get("reaction") or {}
    if chapter == "S01" and stage == "W1" and phase == "reaction":
        return ("frustration", "agreement_break", "uncertainty", "avoidance"), "S01 / кабинет · опоздание"
    if chapter == "S01" and stage == "W2" and action in {"contact", "wait", "abstain"}:
        measures = ("agreement_break", "uncertainty", "conflict")
        # There is no previously observed action to transfer if the client did
        # not ask for clarification earlier.
        if reaction.get("action") == "ask":
            measures += ("transfer",)
        return measures, "S01 / отделение · изменение времени"
    if chapter == "S03" and action in {"contact_team", "decline_support"}:
        return ("help", "refusal"), "S03 / предложение поддержки"
    if chapter == "S04" and action in {"own_action", "shift_blame", "explain_only", "self_judgment",
                                       "name_action_outside", "defer_responsibility"}:
        return ("responsibility",), "S04 / просьба назвать свою ответственность"
    if chapter == "S06":
        if action in {"initiative_first", "wait_first", "repeat_initiative", "repeat_wait"}:
            ids = ("unprompted", "conflict") if stage == "W4" else ("unprompted",)
            return ids, "S06 / противоречивое правило без указания"
        if action in {"propose_talk", "wait_for_mentor"}:
            ids = ("conflict", "follow_through") if reaction.get("action") == "plan_initiative" else ("conflict",)
            return ids, "S06 / возможность предложить разговор"
        if action in {"attend_talk", "miss_talk"}:
            return ("follow_through",), "S06 / ранее согласованное время"
    return (), None


def evidence_rows(events: Iterable[Mapping]) -> list[dict]:
    """Only explicit opportunities coded by the experiment design are eligible.

    Unknown outcome means the opportunity occurred and was not classifiable. An
    absent opportunity is different. Never score role speeches or staged geometry.
    """
    rows = []
    definitions = {m.id: m for m in MEASURES}
    for event in events:
        if event.get("actor_id", event.get("actor")) not in {"client", "participant"}:
            continue
        outcome = event.get("action")
        opportunities, context = _strategy(event)
        if "opportunities" in event and "snapshot" not in event:
            opportunities = event["opportunities"]
            context = event.get("comparison_key") or event.get("world_id")
        for measure_id in dict.fromkeys(opportunities):
            measure = definitions.get(measure_id)
            if measure is None:
                continue
            result = 1 if outcome in measure.positive else 0 if outcome in measure.negative else None
            rows.append({"measure": measure.id, "event": _event_key(event), "action": outcome,
                         "result": result, "origin": "OBSERVED", "phase": event.get("world_id"),
                         "context": context,
                         "authorship": event.get("source", "unknown")})
    return rows


def _aggregate(rows: list[dict]) -> dict:
    known = [row for row in rows if row["result"] is not None]
    return {
        "n": sum(row["result"] for row in known), "N": len(known),
        "unknown": len(rows) - len(known), "rows": rows,
        "repeats": len(known) > len({row["context"] for row in known}),
        "mixed": len({row["result"] for row in known}) > 1,
        "persistence": "не установлена" if len(known) < 2 else "требуется проверка задержки и условия без подсказок",
    }


_CONSEQUENCE_KINDS = frozenset({
    "receipt", "undelivered", "request_received", "request_undelivered", "talk_held", "talk_missed",
})


def therapy_life_cycle(events: list[dict]) -> dict:
    """Ordered markers for therapy → life → retest without causal interpretation."""
    stages = (
        ("meeting", ("begin", "close_meeting", "finish"), ("world", "opening", "decision", "close")),
        ("memory_write", ("permit_memory", "decline_memory", "recall"), ("consent", "recall", "decline_memory")),
        ("outside_decision", tuple(), ("outside_decision",)),
        ("consequence", tuple(), _CONSEQUENCE_KINDS),
        ("retest", ("enter_return", "repeat_initiative", "repeat_wait", "repeat_action"), ("return_entry", "decision")),
        ("next_meeting", ("enter_return",), ("return_entry", "world")),
        ("interim_conclusion", ("end_return", "check_delivery"), ("close", "observation")),
    )
    markers: list[dict] = []
    for event in events:
        action, kind = event.get("action"), event.get("type", event.get("kind"))
        world_id = event.get("world_id")
        for stage, actions, kinds in stages:
            if action in actions or kind in kinds or (stage == "consequence" and kind in _CONSEQUENCE_KINDS):
                markers.append({
                    "stage": stage, "event": event["id"], "world_id": world_id,
                    "action": action, "kind": kind, "ordinal": event.get("ordinal"),
                    "label": event.get("line") or action,
                })
                break
    seen = set()
    ordered = []
    for row in markers:
        key = (row["stage"], row["event"])
        if key in seen:
            continue
        seen.add(key)
        ordered.append(row)
    return {
        "markers": ordered,
        "summary": " → ".join(dict.fromkeys(row["stage"] for row in ordered)) or "цикл не начат",
        "caveat": "Маркеры фиксируют порядок записи, не влияние терапии на жизнь.",
    }


def project(events: list[dict]) -> dict:
    rows = evidence_rows(events)
    points = [{"id": "T0", "event": None, "label": "До начала", "kind": "baseline",
               "measures": {m.id: _aggregate([]) for m in MEASURES}}]
    row_index = {row["event"] for row in rows}
    kinds = {"question", "decision", "release", "close", "world", "outside_decision", "receipt",
             "undelivered", "recall", "consent", "observation", "decline", "place", "assign"}
    by_measure = {m.id: [] for m in MEASURES}
    previous: dict[tuple, int] = {}
    for event in events:
        key = _event_key(event)
        kind = event.get("type", event.get("kind"))
        if "snapshot" not in event and key not in row_index and kind not in kinds:
            continue
        reversals = []
        for row in (r for r in rows if r["event"] == key):
            by_measure[row["measure"]].append(row)
            comparable = row["measure"], row["context"]
            if previous.get(comparable) == 1 and row["result"] == 0:
                reversals.append(row["measure"])
            if row["result"] is not None and row["context"] is not None:
                previous[comparable] = row["result"]
        points.append({"id": f"T{len(points)}", "event": key,
                       "label": event.get("line") or event.get("action", ""), "kind": kind,
                       "phase": event.get("world_id"), "reversals": reversals,
                       "measures": {m.id: _aggregate(list(by_measure[m.id])) for m in MEASURES}})
    return {
        "definitions": [m.definition() for m in MEASURES],
        "points": points,
        "cycle": therapy_life_cycle(events),
    }


def compare_points(a: dict, b: dict) -> list[dict]:
    comparisons = []
    for measure in MEASURES:
        left, right = a["measures"][measure.id], b["measures"][measure.id]
        left_contexts = {row["context"] for row in left["rows"] if row["result"] is not None}
        right_contexts = {row["context"] for row in right["rows"] if row["result"] is not None}
        if not left["N"] or not right["N"]:
            outcome = "Недостаточно данных"
        elif left_contexts != right_contexts:
            outcome = "Разный состав наблюдений"
        else:
            gap = right["n"] * left["N"] - left["n"] * right["N"]
            outcome = "Доля не изменилась" if not gap else "Действие стало чаще" if gap > 0 else "Действие стало реже"
        comparisons.append({"id": measure.id, "title": measure.title, "a": left, "b": right, "outcome": outcome})
    return comparisons


def absence_of_difference_notes(
    state: Mapping,
    other: Mapping | None = None,
    *,
    scored: Mapping[str, Mapping] | None = None,
) -> list[str]:
    """Candidate explanations when coded outcomes do not diverge. Not causes."""
    notes: list[str] = []
    scores = scored or project(state.get("events", []))["points"][-1]["measures"]
    thin = sum(1 for measure in MEASURES if scores[measure.id]["N"] < 2)
    if thin:
        notes.append(
            f"Для {thin}/{len(MEASURES)} показателей меньше двух сопоставимых наблюдений — "
            "чувствительность доли низкая."
        )
    if other is not None:
        def outside_action(branch: Mapping) -> str | None:
            choice = next((event for event in branch.get("events", [])
                           if event.get("world_id") == "W2" and event.get("type") == "outside_decision"), None)
            return None if choice is None else choice.get("action")

        left, right = outside_action(state), outside_action(other)
        if left is not None and left == right:
            notes.append(
                f"Внешние коды действия совпали («{left}»). Одинаковый исход — допустимый результат, "
                "не повод усиливать различия."
            )
        if state.get("question", {}).get("condition") != other.get("question", {}).get("condition"):
            notes.append(
                "Формулировки вопросов различаются, но этого недостаточно для вывода о методе "
                "без расхождения наблюдаемых действий."
            )
        if state.get("world_hash") == other.get("world_hash"):
            notes.append("Внешнее расписание совпадает; расхождение, если появится, не объясняется разным миром.")
    notes.extend([
        "Проверить ветки с/без согласованной памяти и повтор в новой ситуации.",
        "Нельзя подгонять сюжет под ожидаемую ненулевую разницу.",
    ])
    return notes


def local_null_delta_checks(stats: Mapping, pivots: Iterable[Mapping] | None = None) -> list[dict]:
    """UI/report helpers for LOCAL when delta_pp is null. Does not alter the ledger."""
    if stats.get("delta_pp") is not None:
        return []
    checks: list[dict] = []
    if int(stats.get("eligible_pairs") or 0) == 0:
        checks.append({
            "id": "no_eligible_y",
            "text": "Нет пар с определённым Y (contact/wait): Δ по коду внешнего действия не считается.",
        })
    withdrawn = int(stats.get("withdrawn_slots") or 0)
    if withdrawn:
        checks.append({
            "id": "chain_stopped",
            "text": (
                f"После остановки на раннем слоте снято {withdrawn} последующих слотов; "
                "внешнее решение участника в этой серии не наблюдалось."
            ),
        })
    guide_actions: list[str] = []
    for row in pivots or ():
        for branch in (row.get("branches") or {}).values():
            latest = branch.get("latest") or {}
            action = latest.get("action")
            if action:
                guide_actions.append(str(action))
            for slot in branch.get("slots") or ():
                if slot.get("slot") == 1 and slot.get("action"):
                    guide_actions.append(str(slot["action"]))
    if guide_actions and len(set(guide_actions)) == 1:
        checks.append({
            "id": "same_guide_action_code",
            "text": (
                f"Зафиксированные ответы на слоте 1 имеют один код действия «{guide_actions[0]}»; "
                "различаются формулировки, не машинный код."
            ),
        })
    checks.extend([
        {"id": "few_observations", "text": "Мало сопоставимых наблюдений для устойчивости доли n/N."},
        {"id": "prompt_similarity", "text": "Инструкции A/B могут быть недостаточно различимы для локальной модели."},
        {"id": "metric_sensitivity", "text": "Метрика Y чувствительна только к contact/wait; pause/finish обнуляют выборку."},
        {"id": "no_forced_gap", "text": "Различия нельзя усиливать искусственно ради ненулевой Δ."},
    ])
    return checks


def chapter_report(state: dict, other: dict | None = None) -> list[dict]:
    """Evidence links resolve to the producing branch's immutable event ID."""
    events = state.get("events", [])
    if not events:
        return []

    def section(title: str, text: str, cited: list[dict]) -> dict:
        return {"title": title, "text": text, "refs": [e["id"] for e in cited]}

    def digest_lines(rows: list[dict], empty: str) -> str:
        return "\n".join(event["line"] for event in rows if event.get("line")) or empty

    before = events[:1]
    meeting = [e for e in events if e["world_id"] == "W1" and e.get("action") in {
        "begin", "close_meeting", "finish", "pause", "resume", "name_boundary",
    }]
    guide = [e for e in events if e.get("actor_id") == "guide" and e.get("world_id") == "W1"]
    response = [e for e in events if e.get("actor_id") == "client" and e.get("world_id") == "W1"
                and e.get("type") in {"opening", "decision"}]
    outside = [e for e in events if e.get("world_id") in {"W2", "W4"}]
    recalls = [e for e in events if e.get("quote") and e.get("memory_refs")]
    recall_ids = {ref for e in recalls for ref in e["memory_refs"]}
    sources = [e for e in events if e["id"] in recall_ids]
    scores = project(events)["points"][-1]["measures"]
    measured = [m for m in MEASURES if scores[m.id]["rows"]]
    compared = ""
    if other is not None:
        choices = {"contact": "запрос", "wait": "ожидание", "abstain": "без решения"}

        def result(branch: dict) -> str:
            choice = next((e for e in branch["events"] if e["world_id"] == "W2" and e["type"] == "outside_decision"), None)
            if choice is None:
                return "сопоставимое решение не записано"
            if branch.get("chapter") != "S01":
                return choice.get("line", "решение зафиксировано")
            facts = branch.get("facts", {})
            delivered = "квитанция есть" if facts.get("request_received") else "квитанции нет"
            return f"{choices[choice['action']]}; {delivered}"

        compared = f"Текущий: {result(state)}. Второй: {result(other)}."
        if state.get("world_hash") != other.get("world_hash"):
            compared += " Внешние условия различаются; сравнение не изолирует решение."
        if state.get("chapter") == "S01":
            compared += " Квитанция не подтверждает время; правило доставки задано симулятором."
    missing = sum(1 for m in MEASURES if not scores[m.id]["N"])
    coded = {row["event"] for m in measured for row in scores[m.id]["rows"]}
    cycle = therapy_life_cycle(events)
    cycle_refs = [marker["event"] for marker in cycle["markers"]]
    cycle_text = cycle["summary"] + ". " + cycle["caveat"]
    absence = absence_of_difference_notes(state, other, scored=scores)
    alt = ("Условия, вопрос, ручной выбор и правила симулятора могут объяснить различия. "
           "Без пар и вмешательств нет вывода о влиянии памяти или встречи.")
    if absence:
        alt += " Если коды действия не разошлись: " + " ".join(absence[:3])
    nxt = ("Сопоставить результаты с тем же внешним правилом и новыми эпизодами; "
           "отдельно проверить ветки с/без согласованной памяти и с разной формулировкой вопроса.")
    if absence:
        nxt += " Кандидаты при нулевой разнице: " + " ".join(absence)
    return [
        section("1. Исходная проблема", before[0].get("line") or "Нет описания ситуации.", before),
        section("2. Состояние перед встречей", "T0 — условия постановки, а не наблюдение личности. До действий знаменатель всех показателей равен нулю.", before),
        section("3. Что произошло на встрече", digest_lines(meeting, "Пока нет зафиксированного итога встречи."), meeting),
        section("4. Действия ведущего", digest_lines(guide, "Действия ведущего ещё не зафиксированы."), guide),
        section("5. Ответ участника", digest_lines(response, "Сопоставимого ответа ещё нет."), response),
        section("6. Память", "\n".join(f"Точная фраза: «{e['quote']}»" for e in recalls)
                or "Разрешённая точная цитата пока не зафиксирована. Это не отсутствие опыта.", sources + recalls),
        section("7. События вне кабинета", digest_lines(outside, "Жизненное испытание ещё не наблюдалось."), outside),
        section("8. Наблюдаемое поведение", "\n".join(
            f"{m.title}: {scores[m.id]['n']}/{scores[m.id]['N']}; "
            f"не классифицировано: {scores[m.id]['unknown']}. {m.limit}" for m in measured
        ) or "Нет завершённых подходящих наблюдений.", [e for e in events if e["id"] in coded]),
        section("9. Варианты", compared or "Второй вариант ещё не создан.", outside),
        section("10. Альтернативные объяснения", alt, guide + outside[:1]),
        section("11. Следующая проверка", nxt, outside[:1]),
        section("12. Надёжность", f"Метрик без классифицированных наблюдений: {missing}/{len(MEASURES)}. "
                "Нет подтверждённой устойчивости, клинического эффекта или вывода о реальном участнике.", []),
        section("13. Цикл встреча–жизнь", cycle_text,
                [e for e in events if e["id"] in cycle_refs]),
    ]
