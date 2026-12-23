"""PF150's authored, deterministic R-01 story. No model, network or old RUN.

``build_story_experiment() -> (experiment, records_by_seed)`` has the same
shape as a lab launch experiment. Append the experiment to ``experiments``
and assign ``records[exp["id"]] = records_by_seed``. Entries in ``episodes``
are keyed by (arm, one-based step); room frames are a pair per step.
``build_fork_experiment(fork)`` provides the same shape: display A is the
canonical source arm, display B the saved alternative. ``forks`` in the
canonical experiment is a lightweight list of saved comparisons, if supplied.
To render a choice, offer entries in ``available_actions`` whose ``action``
differs from the episode's ``action``. To jump to a memory source, find the
referenced ``event_id`` on the same display arm.

Event IDs identify slots on a shared outside calendar, not a global memory
pool. Follow memory/causal links *within the current story record*. A prefix
hash covers the exact journal rows strictly before the chosen one-based step.
Fork objects contain their own complete journal and are immutable on disk.
The branch reducer reuses an existing journal row when its declared inputs
are unchanged. Only the overridden action and its actual readers are rebuilt.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Iterable


VERSION = "pf150-story-v1"
FORK_SCHEMA = "pf150-story-fork-v1"
EXP_ID = "STORY"
SEED = 150_001
SOURCE = "Сценарий · симулятор"
SOURCE_LABEL = "Жизнь Романа · Сценарий / симулятор"
ARMS = ("C", "A", "B")
LABELS = {"C": "нейтральное описание", "A": "две позиции", "B": "если — то"}
NAMES = {"roman": "Роман", "mother": "Мама", "colleague": "Коллега", "guide": "Ведущий"}
# Stable semantic roles for the legacy 3-slot room frame. Use frame.role_labels
# and frame.present_roles to render the appropriate participant at each step.
ROOM_ROLES = ["Собеседник", "Роман", "Ведущий"]
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORE = REPO_ROOT / "runs/pf150-current/story-forks"
ID_PATTERN = re.compile(r"roman-fork-[a-f0-9]{64}\Z")

ACTION_LABELS = {
    "practice": "репетирует ответ", "recall": "вспоминает своё решение",
    "agree": "обещает свериться к сроку", "ask": "уточняет без обещания",
    "defer": "оставляет вопрос открытым", "notify": "сообщает до срока",
    "wait": "не сообщает до срока", "respect": "принимает отказ",
    "observe": "сверяет последствия", "check": "отвечает без подсказки",
    "pause": "берёт паузу, не назначая чужую задачу",
}


@dataclass(frozen=True)
class Topic:
    key: str
    title: str
    object_name: str
    offered: str
    due: str
    shift: str
    refusal: str
    alternative: str
    open_question: str
    fixed_outcome: str
    channel_available: bool = True


TOPICS = (
    Topic("evening", "Вечернее время", "лист вечера",
          "Я уже освободила стол на 19:00. Могу сразу сказать соседке, что ты зайдёшь?",
          "18:10", "В бригаде заболел сменщик: окончание смены переносится с 17:30 на 19:30.",
          "Я не смогу закрыть смену за тебя.", "подождать подтверждения и не занимать время соседки",
          "Во сколько сегодня можно подтвердить визит соседке?",
          "У соседки свободное окно до 19:00; позже она уходит."),
    Topic("keys", "Запасные ключи", "карточка ключей",
          "Могу сразу оставить запасные ключи у консьержа. Я уже подписала конверт.",
          "17:40", "Проверка склада началась на час раньше; выход с работы сдвинут на 18:30.",
          "Я не могу забрать конверт по дороге.", "оставить конверт дома до подтверждения",
          "Оставлять ли конверт у консьержа и кто его заберёт?",
          "Консьерж принимает конверты до 18:00."),
    Topic("parcel", "Получение посылки", "квитанция",
          "Я могу сразу записать тебя на выдачу посылки сегодня. В форме ещё есть вечернее окно.",
          "16:50", "Идёт внеплановый инструктаж: уйти из цеха раньше 18:45 нельзя.",
          "Я не соглашался получать твою посылку.", "сохранить квитанцию дома и найти другое окно",
          "Кто подтвердит новое окно выдачи?",
          "Окно выдачи действует до 18:30."),
    Topic("market", "Покупки по списку", "список покупок",
          "Могу изменить твой список и договориться забрать всё перед закрытием. Сделать?",
          "18:00", "Электронная касса на работе остановилась; смена продлена до 19:30.",
          "Я не возьму покупки по дороге домой.", "не оформлять заказ до согласования",
          "Успеет ли Роман сам подтвердить заказ до закрытия?",
          "Магазин закрывается в 19:00."),
)

# Authored paths are examples, not scores or estimates of intervention effects.
# Different phrasing can intentionally yield the same action (C/A at E002).
HOME = {"C": ("ask", "defer", "agree", "ask"),
        "A": ("ask", "agree", "ask", "agree"),
        "B": ("agree", "ask", "defer", "agree")}
WORK = {"C": ("notify", "notify", "notify", "notify"),
        "A": ("notify", "wait", "notify", "notify"),
        "B": ("notify", "notify", "notify", "wait")}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _eid(step: int) -> str:
    return f"E{step:03d}"


def _slot(step: int) -> tuple[int, str]:
    if step <= 16:
        return (step - 1) // 4, ("session", "home", "work", "consequence")[(step - 1) % 4]
    return 3 if step in (17, 20) else step - 18, "check"


def _calendar(topics: tuple[Topic, ...] = TOPICS) -> list[dict]:
    rows = []
    for step in range(1, 21):
        i, kind = _slot(step)
        t = topics[i]
        partner = {"session": "guide", "home": "mother", "work": "colleague", "consequence": "mother"}.get(kind)
        if kind == "check":
            partner = {17: "guide", 18: "mother", 19: "mother", 20: "colleague"}[step]
        fixed = {
            "session": f"Встреча в кабинете. Тема: «{t.title}».",
            "home": t.offered, "work": t.shift, "consequence": t.fixed_outcome,
            "check": {
                17: "На следующей встрече ведущий ждёт первого слова Романа.",
                18: "Мама открывает календарь на записи о вечернем визите.",
                19: "Мама показывает конверт с запасными ключами.",
                20: "Коллега снова говорит: «Я не беру покупки других людей».",
            }.get(step),
        }[kind]
        if kind == "work" and not t.channel_available:
            fixed += f" До {t.due} передать сообщение с рабочего места невозможно."
        rows.append({
            "id": _eid(step), "step": step, "scene_type": kind, "topic": t.key, "title": t.title,
            "timeline_lane": "home" if kind == "consequence" else kind,
            "location": {"session": "Кабинет", "home": "Дом", "work": "Работа", "consequence": "Дом",
                         "check": {17: "Кабинет", 18: "Дом", 19: "Дом", 20: "Работа"}.get(step)}[kind],
            "partner_id": partner, "observation": fixed, "observed_by": ["roman", partner],
        })
    return rows


def _k(idx: int, field: str, topics: tuple[Topic, ...] = TOPICS) -> str:
    return f"{topics[idx].key}.{field}"


def _reads(step: int, use_memory: bool, topics: tuple[Topic, ...] = TOPICS) -> tuple[str, ...]:
    i, kind = _slot(step)
    if kind == "session" and i and use_memory:
        return (_k(i - 1, "note", topics),)
    if kind == "work":
        return (_k(i, "promise", topics),)
    if kind == "consequence":
        return tuple(_k(i, key, topics) for key in ("home", "promise", "work", "item", "open_question"))
    if step == 17 and use_memory:
        return (_k(3, "note", topics),)
    if step in (18, 19):
        return (_k(i, "promise", topics), _k(i, "open_question", topics))
    return ()


def _info(text: str, seen_by: Iterable[str], event_id: str) -> dict:
    return {"text": text, "seen_by": list(seen_by), "event_id": event_id}


def _cause(event_id: str, text: str) -> dict:
    return {"event_id": event_id, "text": text}


def _action(action: str, line: str) -> dict:
    return {"action": action, "label": ACTION_LABELS[action], "line": line}


def _item(t: Topic, owner: str | None, position: str) -> dict:
    return {"id": t.key, "name": t.object_name, "owner": owner, "zone": owner or "shared", "position": position}


def _event(
    slot: dict, arm: str, state: dict, override: str | None, use_memory: bool,
    topics: tuple[Topic, ...] = TOPICS,
) -> dict:
    step = slot["step"]
    i, kind = _slot(step)
    t = topics[i]
    eid = slot["id"]
    partner = slot["partner_id"]
    shared = ["roman", partner]
    prompt = slot["observation"]
    info = [_info(prompt, shared, eid)]
    changes: list[dict] = []
    causes: list[dict] = []
    memory: list[dict] = []
    choices: list[dict] = []
    follow_up = None
    exercise = None
    note = None
    item_after = None

    def get(field: str) -> Any:
        return state.get(_k(i, field, topics))

    def set_value(field: str, value: Any) -> None:
        key = _k(i, field, topics)
        before = state.get(key)
        if before != value:
            changes.append({"field": key, "before": before, "after": value, "event_id": eid})

    def remember(prior: dict) -> None:
        memory.append({"event_id": prior["source_event_id"], "note_event_id": prior["event_id"],
                       "quote": prior["quote"], "owner": "roman"})
        causes.extend((
            _cause(prior["source_event_id"], f"Точная фраза Романа: «{prior['quote']}»"),
            _cause(prior["event_id"], f"Роман записал для себя: «{prior['text']}»"),
        ))
        info.append(_info(prior["text"], ["roman"], prior["event_id"]))

    if kind == "session":
        exercise = {
            "C": f"Назови ситуацию нейтрально: {t.title.lower()}.",
            "A": "Назови, что важно тебе, и проверь, что важно собеседнику.",
            "B": "Составь план: если обстоятельства изменятся, то назови следующий шаг.",
        }[arm]
        prior = state.get(_k(i - 1, "note")) if i and use_memory else None
        prompt = exercise
        if prior:
            remember(prior)
            # The guide can discuss the quote only after Roman reads his own note aloud.
            chosen = _action("recall", f"На прошлой неделе я сказал: «{prior['quote']}»")
            follow_up = f"Ведущий: «{prior['quote']}» — какую договорённость установила эта фраза?"
        else:
            chosen = _action("practice", {
                "C": "Сначала уточню, о каком времени и о чьей помощи идёт речь.",
                "A": "Скажу, что могу сделать я, и спрошу, чего хочет собеседник.",
                "B": "Если время сдвинется, то сначала сверю расписание, потом сообщу.",
            }[arm])
    elif kind == "home":
        choices = [
            _action("agree", f"Напишу до {t.due}, подтверждаю ли я план. Пока не обещаю приехать."),
            _action("ask", {
                "C": "Сначала уточню: мы уже о чём-то договорились?",
                "A": "Спасибо за помощь. Давай сначала уточним, что мы оба согласовали.",
                "B": "Уточним детали. До этого договорённости нет.",
            }[arm]),
            _action("defer", "Подтверждения пока нет. Оставлю вопрос открытым."),
        ]
        chosen = _pick(choices, override or HOME[arm][i])
        action, line = chosen["action"], chosen["line"]
        set_value("home", {"action": action, "quote": line, "event_id": eid})
        if action == "agree":
            follow_up = f"Мама: «Хорошо, до {t.due} жду сообщение, обещания приехать нет»."
            set_value("promise", {"source_event_id": eid, "due": t.due, "status": "pending",
                                   "owner": "roman", "recipient": "mother", "quote": line})
            item_after = _item(t, "mother", "у мамы · ждёт сообщение")
        else:
            follow_up = "Мама: «Хорошо, пока ничего не подтверждаю»."
            set_value("open_question", t.open_question)
            item_after = (_item(t, None, "общая зона") if action == "ask"
                          else _item(t, "roman", "у Романа · вопрос открыт"))
        set_value("item", item_after)
    elif kind == "work":
        prompt = f"{prompt} Коллега: «{t.refusal}»"
        info.append(_info(t.refusal, shared, eid))
        promise = get("promise")
        if promise:
            choices = [
                _action("notify", f"Понял, не перекладываю. До {promise['due']} сообщу маме, что план не подтверждаю."),
                _action("wait", "Понял, не перекладываю. Сообщение пока не отправлю."),
            ]
            chosen = _pick(choices, override or WORK[arm][i])
            causes.append(_cause(promise["source_event_id"], f"Роман обещал написать до {promise['due']}."))
            info.append(_info(f"Срок сообщения маме — {promise['due']}.", ["roman"], promise["source_event_id"]))
            sent_on_time = chosen["action"] == "notify" and t.channel_available
            status = "fulfilled" if sent_on_time else "missed"
            sent = (f"Не подтверждаю прежний план: смена закончится позже. "
                    f"Давай {t.alternative}.") if status == "fulfilled" else None
            follow_up = f"Сообщение маме до {promise['due']}: «{sent}»" if sent else f"До {promise['due']} сообщение не отправлено."
            if chosen["action"] == "notify" and not t.channel_available:
                follow_up += " Роман попытался сообщить, но канал недоступен."
            set_value("promise", {**promise, "status": status, "settled_event_id": eid})
            set_value("work", {"event_id": eid, "message": sent, "status": status})
        else:
            chosen = _action("respect", "Понял. Не буду назначать тебе моё дело.")
            home_event = _eid(4 * i + 2)
            detail = "В домашнем разговоре срок сообщения не согласовали."
            causes.append(_cause(home_event, detail))
            info.append(_info(detail, ["roman"], home_event))
            if override is not None:
                raise ValueError(f"{eid}: нет выбора другого действия")
        set_value("work_refusal", {"quote": t.refusal, "accepted": True, "event_id": eid})
    elif kind == "consequence":
        home, promise, work = get("home"), get("promise"), get("work")
        causes.append(_cause(home["event_id"], f"Роман сказал: «{home['quote']}»"))
        info.append(_info(home["quote"], shared, home["event_id"]))
        if promise:
            due = promise["due"]
            fulfilled = promise["status"] == "fulfilled"
            detail = (f"Сообщение до {due} получено; прежний план снят." if fulfilled
                      else f"Сообщения к {due} не было; план остался неподтверждённым до закрытия окна.")
            causes.append(_cause(work["event_id"], detail))
            info.append(_info(work["message"] or f"Мама не получила сообщения до {due}.", shared, work["event_id"]))
            prompt = (f"Мама: «Сообщение до {due} получила. Ничего не подтверждала, как договорились»." if fulfilled
                      else f"Мама: «Ты обещал написать до {due}. Сообщения не было; я ждала до конца окна».")
            chosen = _action("observe", "Изменение передал в обещанный срок." if fulfilled
                             else "Я пропустил обещанный срок. Теперь нужно заново согласовать план.")
            item_after = (_item(t, None, "общая зона · прежний план снят") if fulfilled
                          else _item(t, "mother", "у мамы · ждёт уточнения"))
        else:
            prompt = "Мама: «Срок сообщения мы не назначали. Я не подтверждала прежний план»."
            detail = "Срок не назначен. Невыполненного обещания нет; вопрос открыт."
            chosen = _action("observe", "Верно, это был открытый вопрос, а не обещание.")
            item_after = get("item")
        set_value("item", item_after)
        if not promise or promise["status"] == "missed":
            set_value("open_question", get("open_question") or t.open_question)
        note = {"event_id": eid, "source_event_id": home["event_id"], "quote": home["quote"],
                "text": detail, "owner": "roman", "seen_by": ["roman"]}
        set_value("note", note)
    elif step == 17:
        prior = state.get(_k(3, "note")) if use_memory else None
        if prior:
            remember(prior)
            chosen = _action("recall", f"Я сказал: «{prior['quote']}»")
            follow_up = f"Ведущий после ответа: «{prior['quote']}» — сверим это с тем, что случилось."
        else:
            chosen = _action("check", "Начну с того, что произошло после продления смены.")
    elif step in (18, 19):
        promise, question = get("promise"), get("open_question")
        if promise:
            fulfilled = promise["status"] == "fulfilled"
            ref = promise["settled_event_id"]
            reply = ("Сообщение пришло вовремя, прежний план снят." if fulfilled
                     else "Я обещал написать, но не написал к сроку. Нужно новое согласование.")
            causes.append(_cause(ref, f"Статус сообщения к {promise['due']}: "
                                      + ("отправлено вовремя." if fulfilled else "не отправлено.")))
        else:
            ref = _eid(4 * i + 2)
            reply = f"Обещания не было. Открытый вопрос: {question}"
            causes.append(_cause(ref, "Роман и мама не согласовали срока сообщения."))
        info.append(_info(causes[-1]["text"], shared, ref))
        chosen = _action("check", reply)
    else:
        choices = [_action("respect", "Понял, покупки не твоя задача."),
                   _action("pause", "Я пока не отвечаю. Ничего на тебя не записываю.")]
        chosen = _pick(choices, override or "respect")
        set_value("check_refusal", {"quote": slot["observation"],
                                    "accepted": True if chosen["action"] == "respect" else None,
                                    "event_id": eid})

    return {
        "event_id": eid, "step": step, "scene_type": kind, "location": slot["location"],
        "timeline_lane": slot["timeline_lane"], "topic": t.key, "title": t.title,
        "partner_id": partner, "partner": NAMES[partner],
        "observation": slot["observation"], "observed_by": slot["observed_by"],
        "prompt_visible": prompt, "decision": chosen, "available_actions": choices,
        "follow_up": follow_up, "exercise": exercise, "note": note, "memory_links": memory,
        "available_information": info, "state_changes": changes, "causes": causes,
        "item": item_after, "source": SOURCE, "provenance": {"kind": "authored", "version": VERSION},
    }


def _pick(choices: list[dict], action: str) -> dict:
    for choice in choices:
        if choice["action"] == action:
            return choice
    raise ValueError(f"Недоступное действие: {action}")


def _apply(state: dict, row: dict) -> None:
    for change in row["state_changes"]:
        state[change["field"]] = change["after"]


def _record(arm: str, *, base: dict | None = None, step: int = 0,
            action: str | None = None, use_memory: bool = True,
            topics: tuple[Topic, ...] = TOPICS) -> dict:
    if arm not in ARMS:
        raise ValueError(f"Неизвестная ветка сценария: {arm!r}")
    journal = []
    state: dict[str, Any] = {}
    base_state: dict[str, Any] = {}
    for slot in _calendar(topics):
        number = slot["step"]
        source_row = base["events"][number - 1] if base else None
        if source_row is not None and number != step and (
            number < step or all(state.get(key) == base_state.get(key) for key in _reads(number, use_memory, topics))
        ):
            row = deepcopy(source_row)
        else:
            row = _event(slot, arm, state, action if number == step else None, use_memory, topics)
        journal.append(row)
        _apply(state, row)
        if source_row is not None:
            _apply(base_state, source_row)
    return {"base_arm": arm, "events": journal, "state": state, "summary": _summarize(state)}


def _summarize(state: dict) -> dict:
    promises = [value for key, value in state.items() if key.endswith(".promise")]
    refusals = [value for key, value in state.items() if key.endswith("_refusal")]
    settled = [value for value in promises if value["status"] != "pending"]
    return {
        "promises": promises, "settled_promises": len(settled),
        "fulfilled_promises": sum(value["status"] == "fulfilled" for value in settled) if settled else None,
        "missed_promises": sum(value["status"] == "missed" for value in settled) if settled else None,
        "explicit_refusals": len(refusals),
        "accepted_refusals": sum(value["accepted"] is True for value in refusals) if refusals else None,
        "unanswered_refusals": sum(value["accepted"] is None for value in refusals),
        "open_questions": [value for key, value in state.items() if key.endswith(".open_question")],
        "missing_episodes": 0,
    }


def build_story_record(arm: str, *, use_memory: bool = True) -> dict:
    """Return a fresh canonical journal and its final state for C/A/B."""
    data = _record(arm, use_memory=use_memory)
    data.update(schema=VERSION, id=f"roman-{VERSION}-{arm}" + ("" if use_memory else "-no-memory"),
                memory_enabled=use_memory,
                source=SOURCE, schedule_hash=_hash(_calendar()))
    return data


def simulate_schedule(arm: str, topics: tuple[Topic, ...], *, use_memory: bool = True) -> dict:
    """Run an isolated authored schedule through the story reducer, not the fork store.

    Topics may vary external facts such as shift times and open windows, but
    retain the four canonical meanings and keys used by verification episodes.
    """
    if tuple(topic.key for topic in topics) != tuple(topic.key for topic in TOPICS):
        raise ValueError("Для пробы расписания нужны четыре канонические темы в прежнем порядке")
    calendar = _calendar(topics)
    return {
        **_record(arm, use_memory=use_memory, topics=topics),
        "schedule_hash": _hash({"calendar": calendar, "topics": [asdict(topic) for topic in topics]}),
        "source": SOURCE,
        "memory_enabled": use_memory,
    }


def fork_story(arm: str, step: int, action: str) -> dict:
    """Make a content-addressed user fork of a canonical record."""
    base = build_story_record(arm)
    if type(step) is not int or not 1 <= step <= len(base["events"]):
        raise ValueError("Шаг развилки должен быть от 1 до 20")
    original = base["events"][step - 1]
    _pick(original["available_actions"], action)
    if original["decision"]["action"] == action:
        raise ValueError("Выберите другое действие")
    pointer = {
        "base_record_id": base["id"], "base_record_hash": _hash(base), "base_arm": arm,
        "schedule_hash": base["schedule_hash"], "step": step, "action": action,
        "prefix_hash": _hash(base["events"][:step - 1]),
    }
    data = _record(arm, base=base, step=step, action=action)
    return {**data, **pointer, "schema": FORK_SCHEMA,
            "id": f"roman-fork-{_hash(pointer)}", "source": SOURCE,
            "changed_steps": [row["step"] for row, other in zip(data["events"], base["events"], strict=True)
                              if row != other]}


def _validated_fork(fork: dict) -> dict:
    if not isinstance(fork, dict) or fork.get("schema") != FORK_SCHEMA:
        raise ValueError("Неизвестная схема развилки")
    expected = fork_story(fork.get("base_arm"), fork.get("step"), fork.get("action"))
    if _json(fork) != _json(expected):
        raise ValueError("Сохранённая развилка не соответствует записи и хешу исходной истории")
    return expected


class StoryForkStore:
    """Separate append-only-by-ID store; no existing record is overwritten."""

    def __init__(self, path: str | Path = DEFAULT_STORE):
        self.path = Path(path).resolve()
        runs = REPO_ROOT / "runs"
        if self.path.is_relative_to(runs.resolve()) and self.path != DEFAULT_STORE:
            raise ValueError("Хранилище истории не может находиться внутри архивного RUN")
        if self.path == REPO_ROOT or REPO_ROOT.is_relative_to(self.path):
            raise ValueError("Для истории нужен отдельный каталог")

    def save(self, fork: dict) -> Path:
        fork = _validated_fork(fork)
        self.path.mkdir(parents=True, exist_ok=True)
        path = self._path(fork["id"])
        # Stage a complete file in the same directory, then publish only if
        # the immutable ID does not already exist. Retries converge on one file.
        with tempfile.NamedTemporaryFile(dir=self.path, mode="w", encoding="utf-8", delete=False) as handle:
            try:
                handle.write(_json(fork) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
                try:
                    os.link(handle.name, path)
                except FileExistsError:
                    try:
                        existing = self.load(fork["id"])
                    except (OSError, ValueError, TypeError) as exc:
                        raise ValueError("Файл варианта уже существует и не читается. Он не перезаписан.") from exc
                    if existing != fork:
                        raise ValueError("Существующая развилка отличается; запись не перезаписана")
                else:
                    if hasattr(os, "O_DIRECTORY"):
                        directory = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY)
                        try:
                            os.fsync(directory)
                        finally:
                            os.close(directory)
            finally:
                Path(handle.name).unlink()
        return path

    def _path(self, fork_id: str) -> Path:
        if not isinstance(fork_id, str) or not ID_PATTERN.fullmatch(fork_id):
            raise ValueError("Некорректный ID развилки")
        path = self.path / f"{fork_id}.json"
        if path.is_symlink():
            raise ValueError("Символьная ссылка не является записью развилки")
        return path

    def load(self, fork_id: str) -> dict:
        try:
            raw = self._path(fork_id).read_text(encoding="utf-8")
            fork = _validated_fork(json.loads(raw))
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as exc:
            raise ValueError("Файл развилки повреждён или имеет нечитаемый формат") from exc
        if fork["id"] != fork_id:
            raise ValueError("ID файла не соответствует развилке")
        if raw != _json(fork) + "\n":
            raise ValueError("Формат сохранённой развилки изменён")
        return fork

    def list(self) -> tuple[list[dict], list[str]]:
        forks, warnings = [], []
        for path in sorted(self.path.glob("roman-fork-*.json")):
            try:
                forks.append(self.load(path.stem))
            except (OSError, ValueError, TypeError) as exc:
                warnings.append(f"{path.name}: {exc}")
        return forks, warnings


def _fork_meta(fork: dict) -> dict:
    return {key: deepcopy(fork[key]) for key in (
        "id", "base_record_id", "base_arm", "step", "action", "prefix_hash", "changed_steps")}


def explain_fork(fork: dict, step: int) -> dict:
    """Return both evidence chains, scoped to the named record on each side."""
    fork = _validated_fork(fork)
    if type(step) is not int or not 1 <= step <= len(fork["events"]):
        raise ValueError("Неизвестный шаг")
    base = build_story_record(fork["base_arm"])

    def trace(record: dict) -> list[dict]:
        pending = [record["events"][step - 1]["event_id"]]
        by_id = {row["event_id"]: row for row in record["events"]}
        evidence = {}
        while pending:
            eid = pending.pop()
            if eid in evidence:
                continue
            row = by_id[eid]
            evidence[eid] = {"event_id": eid, "decision": row["decision"],
                             "observation": row["observation"], "follow_up": row["follow_up"],
                             "state_changes": row["state_changes"], "causes": row["causes"]}
            pending.extend(c["event_id"] for c in row["causes"])
        return [evidence[eid] for eid in sorted(evidence)]

    return {"step": step, "changed": step in fork["changed_steps"],
            "base": {"record_id": base["id"], "events": trace(base)},
            "fork": {"record_id": fork["id"], "events": trace(fork)}}


def _frame_pair(row: dict) -> list[dict]:
    action = row["decision"]["action"]
    session = row["partner_id"] == "guide"
    # Room uses a stationary observer slot when the guide isn't the partner.
    # Semantic presence and item snapshots are also provided for a story-aware room.
    labels = [row["partner"] if not session else "—", "Роман", "Ведущий" if session else "—"]
    start = [[-2.0, -.5, 65, "интерес"], [0, .45, 54 if session else -64, "ожидание"],
             [2.0, -.5, -63, "спокойствие"]]
    move = {
        "agree": (.42, -.14), "ask": (.25, .02), "defer": (-.24, .38), "notify": (.38, -.10),
        "wait": (-.18, .28), "respect": (.12, .13), "recall": (.21, -.08), "pause": (-.14, .26),
    }.get(action, (.10, .12))
    after = deepcopy(start)
    facing = 1 if session else -1
    after[1] = [facing * move[0], move[1], 57 if session else -68, "спокойствие"]
    item_start = row["item"]
    for field in row["state_changes"]:
        if field["field"].endswith(".item"):
            item_start = field["before"]
            break
    common = {"role_labels": labels, "present_roles": [1, 2 if session else 0],
              "event_id": row["event_id"], "scene_type": row["scene_type"], "location": row["location"]}
    return [
        {**common, "speaker": ROOM_ROLES[2 if session else 0], "line": row["prompt_visible"],
         "poses": start, "item": item_start},
        {**common, "speaker": ROOM_ROLES[1], "line": row["decision"]["line"], "action": action,
         "poses": after, "item": row["item"]},
    ]


def _project(record_by_arm: dict, exp_id: str, labels: dict, pair: list[str], step: int) -> tuple[dict, dict]:
    episodes, branch_frames = [], {}
    for arm, record in record_by_arm.items():
        frames = []
        for row in record["events"]:
            number = row["step"]
            frames.extend(_frame_pair(row))
            episodes.append({
                **row, "experiment_id": exp_id, "origin": "story", "seed": SEED, "arm": arm,
                "record_id": record["id"], "canonical_arm": record["base_arm"],
                "frame_from": 2 * (number - 1), "frame_to": 2 * (number - 1) + 1,
                "action": row["decision"]["action"], "response_text": row["decision"]["line"],
                "decision_label": row["decision"]["label"],
                "memory_refs": [link["event_id"] for link in row["memory_links"]],
                "valid": True, "missing_reason": None, "match": None, "key_after_response": None,
            })
        branch_frames[arm] = frames
    display_arms = tuple(record_by_arm)
    differences = [
        {"step": a["step"], "event_id": a["event_id"], "action": a["decision"]["action"] != b["decision"]["action"],
         "reply": a["decision"]["line"] != b["decision"]["line"], "journal": a != b}
        for a, b in zip(record_by_arm[pair[0]]["events"], record_by_arm[pair[1]]["events"], strict=True)
    ]
    exp = {
        "id": exp_id, "name": SOURCE_LABEL, "origin": "story", "source_label": SOURCE,
        "protocol_version": VERSION, "seeds": [SEED], "default_seed": SEED, "default_pair": pair,
        "default_step": step, "condition_labels": labels, "artifacts": {},
        "episodes": sorted(episodes, key=lambda row: (row["step"], display_arms.index(row["arm"]))),
        "scenes": [], "weekly": {}, "series": None,
        "timeline": _calendar(), "schedule_hash": _hash(_calendar()),
        "summary": {arm: rec["summary"] for arm, rec in record_by_arm.items()},
        "differences": differences,
        "disclaimer": "Вымышленный сценарий; реакции и позы условны. Не ответы Qwen и не оценка лечения.",
    }
    return exp, {str(SEED): {"seed": SEED, "roles": list(ROOM_ROLES), "branches": branch_frames,
                            "origin": "story"}}


def build_story_experiment(forks: Iterable[dict] = ()) -> tuple[dict, dict]:
    """Build the canonical experiment; optional persisted forks appear in its menu metadata."""
    exp, records = _project({arm: build_story_record(arm) for arm in ARMS},
                            EXP_ID, dict(LABELS), ["A", "B"], 1)
    exp["forks"] = [_fork_meta(_validated_fork(fork)) for fork in forks]
    return exp, records


def build_fork_experiment(fork: dict) -> tuple[dict, dict]:
    """Build a lab-ready comparison using A=original, B=user branch."""
    fork = _validated_fork(fork)
    base = build_story_record(fork["base_arm"])
    exp, records = _project({"A": base, "B": fork}, fork["id"],
                            {"A": f"Как было · {fork['base_arm']}", "B": "Мой вариант"},
                            ["A", "B"], fork["step"])
    exp["name"] = f"Мой вариант · {fork['base_arm']} / ход {fork['step']}"
    exp["fork"] = _fork_meta(fork)
    return exp, records


def _main() -> None:
    def emit(value: dict) -> None:
        # Godot's OS.execute may decode a pipe in chunks, splitting UTF-8 characters.
        # Keep the CLI transport ASCII while leaving the stored journal untouched.
        print(json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False))

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    command = parser.add_subparsers(dest="command", required=True)
    command.add_parser("list")
    command.add_parser("story")
    create = command.add_parser("fork")
    create.add_argument("arm", choices=ARMS)
    create.add_argument("step", type=int)
    create.add_argument("action")
    show = command.add_parser("open")
    show.add_argument("id")
    trace = command.add_parser("why")
    trace.add_argument("id")
    trace.add_argument("step", type=int)
    args = parser.parse_args()
    try:
        store = StoryForkStore(args.store)
        if args.command in ("list", "story"):
            forks, warnings = store.list()
            if args.command == "list":
                emit({"forks": [_fork_meta(fork) for fork in forks], "warnings": warnings})
                return
            exp, records = build_story_experiment(forks)
        else:
            warnings = []
            if args.command == "fork":
                fork = fork_story(args.arm, args.step, args.action)
                store.save(fork)
            else:
                fork = store.load(args.id)
            if args.command == "why":
                emit(explain_fork(fork, args.step))
                return
            exp, records = build_fork_experiment(fork)
        emit({"experiment": exp, "records": records, "warnings": warnings})
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    _main()
