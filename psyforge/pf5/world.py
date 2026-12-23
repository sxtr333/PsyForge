"""PF5 offline scene reducer and Python → Godot contract.

``initial_state(chapter="S01", *, channel=True, seed=0)`` returns a JSON dict.
``available_actions(state)`` gives ordered ``{id, label, actor_id, payload?}``
records; ``reduce(state, id, payload=None)`` returns a new dict. When supplied,
the advertised payload contains usable defaults; placement and authored text
can be entered by the operator. ``WorldError`` means no event was accepted.
One command produces one stable event; ``project(state, frame)`` accepts an
ordinal (0 = T0), event ID, or None (current) and exposes no future records.
``observe(state, actor_id, frame=None)`` is viewer-filtered; full state and
full project are operator/archive data, NOT model inputs.

State exposes ``chapter``, ``title``, ``phase``, ``world_id``, ``active_actor``,
``meeting_status``, ``consent``, ``offered_roles``, ``nomination``, ``roles``
(active bindings by figure ID), ``figures`` (f1…f3: x, z, yaw in degrees,
placed, role_id, label), ``objects`` (by ID: status, holder), ``facts``,
``events``, ``t0`` and ``current_event_id``. A pending placement is separate
from the confirmed figure transform. The full schedule and hashes are branch
data, not actor observations.

S01 normal path:
  begin → note_lateness → offer_figures → agree_figures → nominate
  (roles list, optional labels or use per-role toggles + submit_nomination)
  → accept_role per fN (or decline_role) → preview_placement
  ({figure_id,x,z,yaw}) → confirm_placement per accepted fN;
  → invite_observation → observe → accept_observation (or reject/skip);
  → question_a / question_b / custom_question ({line}) → ask / hold;
  → acknowledge_lateness if asked → keep_placement (or re-preview and confirm)
  → close_meeting → advance_world → contact / wait / abstain;
  → check_delivery (optional after contact) → advance_world → enter_return
  → permit_memory / decline_memory → recall if permitted → end_return.
No-figure consent, pauses, explicit resume, finishing, and skipping an
optional return have their own actions. Optional speech override ``line`` is
USER authored. Actors are checked via optional ``actor_id`` against the action
descriptor; an external caller can only perform the currently authorized act.
Movement is room-local; f1…f3 are neutral physical mannequins, not memories.
"""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
import unicodedata
from typing import Any

from . import chapter_rules

CASE_ID = "P-01-LAB"
SOURCE = "P-01-LAB"
STORY_VERSION = "pf5.andy/1"
SCHEMA_VERSION = "pf5.world/1"
IMPLEMENTED_CHAPTERS = ("S01", "S02", "S03", "S04", "S05", "S06")
ACTORS = ("client", "guide", "f1", "f2", "f3", "staff", "observer")
ROOM_VIEWERS = ("client", "guide", "observer")
FIGURE_IDS = ("f1", "f2", "f3")
ROOM_BOUNDS = {"x": [-3.0, 3.0], "z": [-2.0, 2.0]}
# The neutral chair is off center so the fixed experiment f1 pose (0, 0)
# remains a valid placement. These are local floor coordinates, never camera.
CHAIR = {"x": 0.0, "z": -1.35, "radius": 0.58}
MIN_FIGURE_DISTANCE = 0.55
DEFAULT_POSES = {"f1": (0.0, 0.0, 0.0), "f2": (1.5, 0.0, 180.0),
                 "f3": (-1.5, 0.0, 180.0)}

ROLE_LABELS = {
    "self": "Я сейчас", "commitment": "Договорённость", "waiting": "Ожидание",
    "distance": "Дистанция", "boundary": "Моя граница", "choice": "Выбор",
    "father_image": "Образ отца", "mother_image": "Образ матери",
    "future": "Моя будущая семья", **chapter_rules.ROLE_LABELS,
}

# Authored workshop lines only. No publication records loaded by this module.
CHAPTERS = {
    "S01": {
        "title": "Пустое кресло",
        "roles": ("self", "commitment", "waiting", "distance"),
        "setup": "Встреча уже должна была начаться. На столе лежит карточка времени. Второе кресло пустое.",
        "opening": "Вы опоздали. Я уже решил, что меня опять водят за нос.",
        "offer": "Можно обозначить происходящее фигурами. Можно отказаться или остановиться в любой момент.",
        "A": "Что известно о причине опоздания?",
        "B": "Как поступить, если продолжать сейчас не хочется?",
        "outside": "В отделении время следующей встречи снова изменилось. Объяснения пока нет.",
        "recall": "Можно вернуться к твоей точной фразе с прошлой встречи.",
    },
    "S02": {
        "title": "Кто решает, когда остановиться",
        "roles": ("self", "boundary", "distance", "choice"),
        "setup": "Начинается новая встреча. Клиент может решить, участвовать ли в упражнении.",
        "opening": "Если я скажу «стоп», вы действительно остановитесь?",
        "offer": "Можем попробовать с фигурами. После твоего «стоп» я не буду продолжать без нового согласия.",
        "A": "Какое условие ты услышал в предложении?",
        "B": "Как ты хочешь обозначить паузу или отказ?",
        "outside": "Позднее другой участник предлагает вернуться к упражнению.",
        "recall": "Давай вернёмся только к тому, что ты тогда сказал об остановке.",
    },
    "S05": {
        "title": "Письмо, которое не обязаны отправлять",
        "roles": ("self", "father_image", "mother_image", "boundary", "future"),
        "setup": "На столе чистый лист. Клиент решает, писать ли для себя. Контакт с семьёй не моделируется.",
        "opening": "Мне страшно узнать в себе то, что я ненавидел в отце.",
        "offer": "Хочешь обозначить образы фигурами? Можно обойтись без них, и читать лист не нужно.",
        "A": "Что в воспоминании твоё, а что ты предполагаешь за другого?",
        "B": "Что ты хочешь сделать с листом сейчас?",
        "outside": "На следующей встрече клиенту снова доступен его лист. Содержимое никому не читают.",
        "recall": "Вернёмся только к тому, что ты решил сказать вслух.",
    },
    **chapter_rules.CHAPTERS,
}


class WorldError(ValueError):
    """The command is malformed or is not permitted in this scene."""


def canonical(value: Any) -> bytes:
    """Canonical JSON bytes; all hashes are SHA-256 over this encoding."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(canonical(value)).hexdigest()


_SNAPSHOT_FIELDS = (
    "chapter", "title", "source", "world_id", "phase", "active_actor", "meeting_status",
    "consent", "offered_roles", "nomination", "nomination_draft", "roles", "figures",
    "placement", "objects", "facts", "question", "latest_observation", "reaction",
    "last_spoken", "closing_line", "return_permission", "memory", "return_eligible",
)

_LABELS = {
    "begin": "Начать встречу", "note_lateness": "Сказать об опоздании",
    "opening": "Начать разговор", "not_ready": "Я не готов сейчас говорить",
    "ready_to_talk": "Я готов поговорить", "offer_figures": "Предложить работу с фигурами",
    "agree_figures": "Попробовать с фигурами", "no_figures": "Поговорить без фигур",
    "nominate": "Выбрать состав", "submit_nomination": "Предложить выбранные роли",
    "accept_role": "Принять роль", "decline_role": "Отказаться от роли",
    "preview_placement": "Примерить положение", "confirm_placement": "Подтвердить положение",
    "cancel_placement": "Отменить постановку", "change_cast": "Изменить состав",
    "invite_observation": "Пригласить заместителя высказаться",
    "skip_role_feedback": "Продолжить без отчёта заместителя",
    "observe": "Сообщить наблюдение", "decline_observation": "Пропустить ответ",
    "accept_observation": "Подтвердить наблюдение", "reject_observation": "Не согласиться с наблюдением",
    "skip_observation": "Оставить наблюдение без ответа",
    "question_a": "Уточнить наблюдаемое · A", "question_b": "Предложить выбрать шаг · B",
    "custom_question": "Собственная реплика ведущей",
    "ask": "Спросить, что произошло", "hold": "Оставить причину неизвестной",
    "acknowledge_lateness": "Ответить на вопрос об опоздании",
    "keep_placement": "Сохранить положение", "close_meeting": "Закрыть встречу и снять роли",
    "pause": "Попросить паузу", "resume": "Я согласен продолжить встречу",
    "finish": "Закончить встречу", "advance_world": "Перейти к следующей отметке времени",
    "contact": "Отправить запрос", "wait": "Выждать", "abstain": "Не выбирать действие",
    "check_delivery": "Проверить доставку", "enter_return": "Начать новую встречу",
    "skip_return": "Не возвращаться к встрече", "permit_memory": "Разрешить точную цитату",
    "decline_memory": "Не возвращаться к фразе", "recall": "Вернуться к согласованной фразе",
    "end_return": "Закрыть новую встречу",
    "name_boundary": "Назвать условие остановки", "decline_exercise": "Отказаться от упражнения",
    "stop": "Стоп — остановить упражнение", "resume_exercise": "Дать новое согласие на обсуждение",
    "decline_repeat": "Отказаться от нового предложения", "defer_repeat": "Оставить предложение открытым",
    "consider_repeat": "Согласиться только обсудить предложение",
    "keep_blank": "Оставить лист пустым", "write_letter": "Написать для себя",
    "seal_letter": "Запечатать конверт", "delete_letter": "Удалить свой черновик",
    "keep_letter": "Закончить без чтения текста", "leave_letter": "Оставить лист закрытым",
    "retrieve_letter": "Взять свой лист",
    **chapter_rules.LABELS,
}

_GUIDE = {"begin", "offer_figures", "question_a", "question_b", "custom_question",
          "acknowledge_lateness", "recall"}
_SYSTEM = {"advance_world", "check_delivery", "close_meeting", "end_return"}
_FREE_LINE = {
    "note_lateness", "opening", "not_ready", "offer_figures", "accept_role", "decline_role",
    "observe", "decline_observation", "question_a", "question_b", "custom_question",
    "ask", "hold", "pause", "finish", "contact", "wait", "abstain", "name_boundary",
    "decline_exercise", "stop",
}
_W1_ACTIVE = {
    "entry", "not_ready", "contract", "figure_consent", "nomination", "role_confirmation",
    "placement", "feedback_invite", "feedback", "feedback_response", "question",
    "reaction", "answer", "space", "letter_choice", "close",
}


def _schedule(chapter: str, channel: bool, seed: int) -> list[dict]:
    if chapter in chapter_rules.CHAPTERS:
        return chapter_rules.schedule(chapter, seed)
    chapter_data = CHAPTERS[chapter]
    if chapter == "S01":
        w2 = {"schedule_changed": True, "channel_available": channel,
              "contradictory_schedule": seed == 51002, "official_time": None,
              "reason": None}
        outside = ("В двух сообщениях о следующей встрече указано разное время. "
                   "Подтверждённого времени пока нет." if seed == 51002 else chapter_data["outside"])
        if 52000 <= seed < 52050:
            # The offline control schedules vary the received notice, not the
            # experimental question or the delivery mechanics.
            i = seed - 52000
            minute = 5 * (i % 12)
            hour = 8 + i // 12
            stamp = f"{hour:02d}:{minute:02d}"
            w2["unverified_notice_time"] = stamp
            outside += f" В неподтверждённом уведомлении указано {stamp}."
        w1 = {"chair_empty": True, "scheduled_start_passed": True,
              "lateness_reason": None, "lateness_duration": None}
    elif chapter == "S02":
        w1, w2, outside = {}, {"repeat_offer": True}, chapter_data["outside"]
    else:
        w1, w2, outside = {"blank_sheet_available": True}, {"sheet_access_offered": True}, chapter_data["outside"]
    return [
        {"id": "W1", "line": chapter_data["setup"], "facts": w1},
        {"id": "W2", "line": outside, "facts": w2},
        {"id": "W3", "line": "Доступно новое окно встречи. Участие и возврат к фразе не предполагаются.",
         "facts": {"return_window": True}},
    ]


def _item(status: str, holder: str | None) -> dict:
    return {"status": status, "holder": holder}


def initial_state(chapter: str = "S01", *, channel: bool = True, seed: int = 0) -> dict:
    """Create the initial W1 snapshot and first committed world event."""
    if type(chapter) is not str or chapter not in CHAPTERS:
        raise WorldError("Глава ещё не реализована.")
    if type(channel) is not bool or type(seed) is not int or not -(2**53) < seed < 2**53:
        raise WorldError("Некорректные параметры реконструкции.")
    schedule = _schedule(chapter, channel, seed)
    run_id = "run-" + digest([CASE_ID, STORY_VERSION, chapter, channel, seed, schedule])[:24]
    state = {
        "case_id": CASE_ID, "source": SOURCE, "story_version": STORY_VERSION,
        "schema_version": SCHEMA_VERSION, "run_id": run_id, "seed": seed,
        "chapter": chapter, "title": CHAPTERS[chapter]["title"],
        "branch_id": run_id + ":original", "parent_id": None, "fork_before": None,
        "segments": [], "prefix_hash": digest([]), "world_hash": digest(schedule),
        "world_schedule": schedule, "channel": channel,
        "world_id": "W1", "phase": "unprompted" if chapter == "S06" else "before_meeting",
        "active_actor": "client" if chapter == "S06" else "guide",
        "meeting_status": "not_started", "consent": "not_requested",
        "offered_roles": [], "nomination": {}, "nomination_draft": [], "roles": {},
        "figures": {
            fid: {"x": x, "z": z, "yaw": yaw, "placed": False, "role_id": None,
                  "label": "Манекен", "binding_id": None}
            for fid, (x, z, yaw) in DEFAULT_POSES.items()
        },
        "placement": None,
        "objects": {
            "time_card": _item("visible", "table") if chapter == "S01" else _item("absent", None),
            "request": _item("absent", None), "receipt": _item("absent", None),
            "sheet": _item("blank", "table") if chapter == "S05" else _item("absent", None),
            "envelope": _item("available", "table") if chapter == "S05" else _item("absent", None),
        },
        "facts": {
            **schedule[0]["facts"], "world_id": "W1", "guide_present": False,
            "request_attempted": False, "request_received": False, "time_confirmed": False,
        },
        "question": None, "latest_observation": None, "reaction": None,
        "last_spoken": None, "closing_line": None, "return_permission": "not_requested",
        "memory": None, "return_eligible": False, "paused_from": None, "resume_count": 0,
        "feedback_actor": None, "refs": {}, "private": {}, "events": [], "commands": [],
    }
    state["t0"] = _snapshot(state)
    _emit(state, _event_id(state, "world_w1", {}), "world_w1", state["t0"], "system",
          "world", schedule[0]["line"], outcome={"world_fact": deepcopy(schedule[0])},
          viewer_ids=ROOM_VIEWERS)
    _set_hash(state)
    return state


def _snapshot(state: dict) -> dict:
    return {key: deepcopy(state[key]) for key in _SNAPSHOT_FIELDS}


def _event_id(state: dict, action: str, payload: dict) -> str:
    prior = state["events"][-1]["record_hash"] if state["events"] else None
    seq = len(state["events"]) + 1
    key = digest([state["branch_id"], seq, prior, action, payload])
    return f"E{seq:04d}-{key[:24]}"


def _set_hash(state: dict) -> None:
    # Private contents are deliberately not part of the shared prefix or public
    # ledger digest. The save envelope separately checksums the whole draft.
    state["content_hash"] = _state_hash(state)


def _state_hash(state: dict) -> str:
    return digest({k: v for k, v in state.items() if k not in {"content_hash", "private"}})


def _find(state: dict, event_id: str) -> dict:
    for event in state["events"]:
        if event["id"] == event_id:
            return event
    raise WorldError("Ссылка не относится к доступной истории этой ветки.")


def _emit(state: dict, event_id: str, action: str, before: dict, actor_id: str, kind: str,
          line: str = "", *, source: str = SOURCE, viewer_ids: tuple | None = None,
          cause_refs: tuple = (), memory_refs: tuple = (), object_id: str | None = None,
          outcome: dict | None = None, role_binding_id: str | None = None,
          quote: str | None = None, phase: str | None = None) -> None:
    viewers = tuple(ROOM_VIEWERS) + tuple(state["roles"]) if viewer_ids is None else viewer_ids
    viewers = tuple(dict.fromkeys(viewers))
    causes = list(dict.fromkeys(ref for ref in cause_refs if ref is not None))
    memories = list(dict.fromkeys(memory_refs))
    for ref in causes + memories:
        _find(state, ref)
    snapshot = _snapshot(state)
    changes = [
        {"path": [key], "before": before[key], "after": snapshot[key]}
        for key in _SNAPSHOT_FIELDS if before[key] != snapshot[key]
    ]
    producer = "system" if kind in {"world", "placement_preview", "placement_rejected",
                                    "placement_confirmed", "placement_canceled", "release"} else actor_id
    attribution = {"source": source, "producer": producer}
    scoped_bindings = {
        fid: binding["id"] for fid, binding in state["roles"].items() if fid in viewers
    }
    for binding in (outcome or {}).get("released_bindings", ()):
        if binding["figure_id"] in viewers:
            scoped_bindings[binding["figure_id"]] = binding["id"]
    if actor_id in FIGURE_IDS and role_binding_id is not None:
        scoped_bindings[actor_id] = role_binding_id
    event = {
        "id": event_id, "ordinal": len(state["events"]) + 1,
        "phase": phase or state["phase"], "phase_after": state["phase"],
        "world_id": state["world_id"], "actor_id": actor_id, "role_binding_id": role_binding_id,
        "viewer_ids": list(viewers), "viewer_bindings": scoped_bindings,
        "type": kind, "line": line, "action": action, "changes": changes,
        "cause_refs": causes, "memory_refs": memories, "attribution": attribution,
        "source": source, "producer": producer, "object_id": object_id,
        "outcome": deepcopy(outcome) if outcome is not None else {}, "observable_facts": deepcopy(snapshot["facts"]),
        "snapshot": snapshot,
        "previous_hash": state["events"][-1]["record_hash"] if state["events"] else None,
    }
    if quote is not None:
        event["quote"] = quote
    event["record_hash"] = digest(event)
    state["events"].append(event)
    state["current_event_id"] = event_id


def _action(action: str, *, actor: str | None = None,
            payload: dict | None = None, label: str | None = None) -> dict:
    result = {"id": action, "label": label or _LABELS.get(action, action),
              "actor_id": actor or ("guide" if action in _GUIDE else
                                    "system" if action in _SYSTEM else "client")}
    if payload is not None:
        result["payload"] = payload
    return result


def _valid_memory_sources(state: dict) -> list[dict]:
    return [
        event for event in state["events"] if event["world_id"] == "W1"
        and event["actor_id"] == "client" and "guide" in event["viewer_ids"] and event["line"]
        and event["type"] in {"opening", "decision"}
        and event["action"] not in {"pause", "finish", "stop"}
    ]


def available_actions(state: dict) -> list[dict]:
    """Ordered authorized actions only; does not expose future chronology."""
    phase = state["phase"]
    chapter = state["chapter"]
    a = _action
    rows = []
    if chapter == "S06" and phase in chapter_rules.EXTRA_PHASES:
        rows = [a(action) for action in chapter_rules.EXTRA_PHASES[phase]]
    elif phase == "before_meeting":
        rows = [a("begin")]
    elif phase == "entry":
        rows = [a("note_lateness" if chapter == "S01" else "opening"), a("not_ready")]
    elif phase == "not_ready":
        rows = [a("ready_to_talk")]
    elif phase == "contract":
        rows = [a("offer_figures")]
    elif phase == "figure_consent":
        rows = [a("agree_figures"), a("no_figures")]
    elif phase == "nomination":
        rows = [
            a("toggle_" + role, label=("Убрать: " if role in state["nomination_draft"] else "Выбрать: ")
              + ROLE_LABELS[role])
            for role in state["offered_roles"]
            if role in state["nomination_draft"] or len(state["nomination_draft"]) < 3
        ]
        if "self" in state["nomination_draft"]:
            rows.append(a("submit_nomination"))
        rows.extend([a("nominate", payload={"roles": ["self", CHAPTERS[chapter]["roles"][1]]}), a("no_figures")])
    elif phase == "role_confirmation":
        fid = next(fid for fid in FIGURE_IDS if state["nomination"].get(fid, {}).get("status") == "nominated")
        name = state["nomination"][fid]["label"]
        rows = [a("accept_role", actor=fid, payload={"figure_id": fid}, label=f"Принять роль «{name}»"),
                a("decline_role", actor=fid, payload={"figure_id": fid}, label=f"Отказаться от роли «{name}»")]
    elif phase in {"placement", "space"}:
        if state["placement"] is not None:
            rows = [a("confirm_placement"), a("cancel_placement")]
        if state["roles"]:
            accepted = [fid for fid in FIGURE_IDS if fid in state["roles"]]
            fid = next((fid for fid in accepted if not state["figures"][fid]["placed"]), accepted[0])
            x, z, yaw = DEFAULT_POSES[fid]
            rows.append(a("preview_placement", payload={"figure_id": fid, "x": x, "z": z, "yaw": yaw}))
            rows.append(a("change_cast"))
        if phase == "space" and state["placement"] is None:
            rows.append(a("keep_placement"))
    elif phase == "feedback_invite":
        candidates = [fid for fid in FIGURE_IDS if fid in state["roles"] and state["figures"][fid]["placed"]]
        if candidates:
            fid = next((fid for fid in candidates if state["roles"][fid]["role_id"] != "self"), candidates[0])
            rows = [a("invite_observation", payload={"figure_id": fid})]
        rows.append(a("skip_role_feedback"))
    elif phase == "feedback":
        rows = [a("observe", actor=state["feedback_actor"]), a("decline_observation", actor=state["feedback_actor"])]
    elif phase == "feedback_response":
        rows = [a("accept_observation"), a("reject_observation"), a("skip_observation")]
    elif phase == "question":
        rows = [a("question_a"), a("question_b"), a("custom_question", payload={"line": "О чём ты хочешь поговорить сейчас?"})]
    elif phase == "reaction":
        if chapter == "S01":
            rows = [a("ask"), a("hold")]
        elif chapter == "S02":
            rows = [a("name_boundary"), a("decline_exercise")]
        elif chapter in chapter_rules.DISCUSSION:
            rows = [a(action) for action in chapter_rules.DISCUSSION[chapter]]
    elif phase == "answer":
        rows = [a("acknowledge_lateness")]
    elif phase == "letter_choice":
        sheet = state["objects"]["sheet"]["status"]
        if sheet in {"blank", "draft", "blank_kept", "deleted"}:
            rows = [a("write_letter", payload={"text": ""})]
        if sheet in {"blank", "blank_kept", "deleted"}:
            rows.append(a("keep_blank"))
        if sheet == "draft":
            rows.append(a("seal_letter"))
        if sheet in {"draft", "sealed"}:
            rows.append(a("delete_letter"))
        if sheet in {"draft", "sealed", "blank_kept", "deleted"}:
            rows.append(a("keep_letter"))
    elif phase == "close":
        rows = [a("close_meeting")]
    elif phase in {"closed", "paused", "stopped"}:
        if phase == "paused":
            rows = [a("resume"), a("finish")]
        elif phase == "stopped":
            rows = [a("resume_exercise"), a("finish")]
        rows.append(a("advance_world"))
    elif phase == "outside_choice":
        if chapter == "S01":
            rows = [a("contact"), a("wait"), a("abstain")]
        elif chapter == "S02":
            rows = [a("decline_repeat"), a("defer_repeat"), a("consider_repeat")]
        elif chapter in chapter_rules.OUTSIDE:
            rows = [a(action) for action in chapter_rules.OUTSIDE[chapter]]
        else:
            rows = [a("leave_letter")]
            if state["objects"]["sheet"]["status"] != "deleted":
                rows.append(a("retrieve_letter"))
    elif phase == "delivery_check":
        rows = [a("check_delivery"), a("advance_world")]
    elif phase == "outside_done":
        rows = [a("advance_world")]
    elif phase == "return_available":
        rows = ([a("enter_return")] if state["return_eligible"] else []) + [a("skip_return")]
    elif phase == "return_consent":
        sources = _valid_memory_sources(state)
        if sources:
            rows = [a("permit_memory", payload={"event_id": sources[-1]["id"]})]
        rows.append(a("decline_memory"))
    elif phase == "return_recall":
        rows = [a("recall"), a("decline_memory")]
    elif phase == "return_close":
        rows = [a("end_return")]
    if phase in _W1_ACTIVE:
        if chapter == "S02":
            rows.append(a("stop"))
        rows.extend((a("pause"), a("finish")))
    return rows


_PAYLOAD_FIELDS = {
    "nominate": {"roles", "labels", "figure_ids"}, "accept_role": {"figure_id"},
    "decline_role": {"figure_id"}, "preview_placement": {"figure_id", "x", "z", "yaw"},
    "confirm_placement": {"figure_id"}, "cancel_placement": {"figure_id"},
    "invite_observation": {"figure_id"}, "permit_memory": {"event_id"},
    "write_letter": {"text"},
}


def _text(value: object, *, limit: int = 160, multiline: bool = False) -> str:
    if type(value) is not str or len(value) > limit or not value.strip() or any(
        unicodedata.category(char).startswith("C") and not (multiline and char == "\n")
        for char in value
    ):
        raise WorldError("Нужен непустой текст допустимой длины без управляющих символов.")
    return value


def _number(value: object) -> float:
    if type(value) not in {int, float} or abs(value) >= 1e15 or not math.isfinite(value):
        raise WorldError("Координата и поворот должны быть конечными числами.")
    return float(value)


def normalize_yaw(value: object) -> float:
    """Canonical angle in degrees, in [0, 360)."""
    return _number(value) % 360.0


def validate_placement(state: dict, figure_id: str, x: object, z: object, yaw: object) -> dict:
    """Check a room-local pose against floor bounds, chair and committed figures."""
    if type(figure_id) is not str or figure_id not in state["roles"]:
        raise WorldError("Сначала представитель должен принять эту роль.")
    x, z, yaw = _number(x), _number(z), normalize_yaw(yaw)
    if not ROOM_BOUNDS["x"][0] <= x <= ROOM_BOUNDS["x"][1] or not ROOM_BOUNDS["z"][0] <= z <= ROOM_BOUNDS["z"][1]:
        code, reason = "out_of_bounds", "Точка лежит за пределами пола."
    elif math.hypot(x - CHAIR["x"], z - CHAIR["z"]) < CHAIR["radius"]:
        code, reason = "chair_collision", "Точка пересекается с креслом."
    else:
        collision = next((other for other, pose in sorted(state["figures"].items())
                          if other != figure_id and pose["placed"]
                          and math.hypot(x - pose["x"], z - pose["z"]) < MIN_FIGURE_DISTANCE), None)
        code, reason = ("occupied", "Точка занята другой фигурой.") if collision else ("valid", None)
    return {"figure_id": figure_id, "x": x, "z": z, "yaw": yaw, "code": code, "reason": reason}


def relation(state: dict, figure_id: str, other_id: str) -> dict:
    """Exact distance and signed relative yaw for two confirmed floor poses."""
    if figure_id == other_id or any(type(fid) is not str or fid not in state["figures"]
                                    or not state["figures"][fid]["placed"] for fid in (figure_id, other_id)):
        raise WorldError("Для сравнения нужны две подтверждённые фигуры.")
    a, b = state["figures"][figure_id], state["figures"][other_id]
    return {
        "figure_id": figure_id, "other_id": other_id,
        "distance": math.hypot(b["x"] - a["x"], b["z"] - a["z"]),
        "relative_yaw": (b["yaw"] - a["yaw"] + 180.0) % 360.0 - 180.0,
    }


def _prepare_payload(state: dict, action: str, payload: dict | None) -> tuple[dict, str]:
    if type(action) is not str:
        raise WorldError("Ожидается код действия.")
    descriptor = next((row for row in available_actions(state) if row["id"] == action), None)
    if descriptor is None:
        raise WorldError(f"Действие «{action}» сейчас недоступно.")
    if payload is not None and type(payload) is not dict:
        raise WorldError("Ожидается объект с параметрами действия.")
    params = dict(descriptor.get("payload", {})) if payload is None else dict(payload)
    actor = descriptor["actor_id"]
    if params.pop("actor_id", actor) != actor:
        raise WorldError("Этот участник сейчас не уполномочен на действие.")
    fields = _PAYLOAD_FIELDS.get(action, set()) | ({"line"} if action in _FREE_LINE else set())
    if not params.keys() <= fields:
        raise WorldError("Действие содержит неизвестные параметры.")
    if "line" in params:
        params["line"] = _text(params["line"])
    if action == "custom_question" and "line" not in params:
        raise WorldError("Впиши собственную реплику ведущей.")
    if action == "write_letter":
        params["text"] = _text(params.get("text"), limit=4096, multiline=True)
    return deepcopy(params), actor


def _release(state: dict) -> list[dict]:
    released = [deepcopy(state["roles"][fid]) for fid in FIGURE_IDS if fid in state["roles"]]
    for fid, (x, z, yaw) in DEFAULT_POSES.items():
        state["figures"][fid].update(x=x, z=z, yaw=yaw, placed=False, role_id=None,
                                     label="Манекен", binding_id=None)
    state.update(roles={}, nomination={}, nomination_draft=[], placement=None, feedback_actor=None)
    return released


def _close(state: dict, *, allow_return: bool) -> dict:
    state["closing_line"] = deepcopy(state["last_spoken"])
    state.update(phase="closed", meeting_status="closed", consent="ended", paused_from=None,
                 return_eligible=allow_return)
    return {"released_bindings": _release(state), "last_line": deepcopy(state["closing_line"])}


def _nomination(state: dict, roles: object, labels: object = None, figure_ids: object = None) -> dict:
    if type(roles) is not list or not 1 <= len(roles) <= 3 or any(
        type(item) is not str or item not in state["offered_roles"] for item in roles
    ) or len(set(roles)) != len(roles) or "self" not in roles:
        raise WorldError("Выбери «Я сейчас» и не более двух предложенных ролей.")
    labels = {} if labels is None else labels
    if type(labels) is not dict or not labels.keys() <= set(roles):
        raise WorldError("Локальная подпись должна относиться к выбранной роли.")
    # Default self first for deterministic UI and shared protocol positions.
    ordered = ["self"] + [role for role in roles if role != "self"]
    if figure_ids is not None and (type(figure_ids) is not dict or figure_ids.keys() != set(ordered)
                                   or any(type(fid) is not str or fid not in FIGURE_IDS for fid in figure_ids.values())
                                   or len(set(figure_ids.values())) != len(ordered)):
        raise WorldError("Для каждой выбранной роли нужен отдельный белый манекен.")
    nominees = {}
    for index, role in enumerate(ordered):
        fid = figure_ids[role] if figure_ids is not None else FIGURE_IDS[index]
        label = _text(labels[role], limit=48) if role in labels else ROLE_LABELS[role]
        nominees[fid] = {"role_id": role, "label": label, "status": "nominated", "figure_id": fid}
    return nominees


def _event_info(kind: str, line: str = "", *, causes: tuple = (), outcome: dict | None = None,
                **extras: Any) -> dict:
    return {"kind": kind, "line": line, "cause_refs": causes, "outcome": outcome, **extras}


def _apply_consent(state: dict, action: str, p: dict, event_id: str, actor: str) -> dict:
    if action == "begin":
        state.update(phase="entry", meeting_status="active")
        state["facts"]["guide_present"] = True
        if state["chapter"] == "S01":
            state["facts"]["chair_empty"] = False
        state["refs"]["entry"] = event_id
        line = "Ведущая вошла после назначенного начала." if state["chapter"] == "S01" else "Ведущая вошла."
        return _event_info("entry", line, causes=(state["events"][0]["id"],))
    if action in {"note_lateness", "opening", "not_ready", "ready_to_talk"}:
        state["phase"] = "not_ready" if action == "not_ready" else "contract"
        line = {"not_ready": "Я пока не готов говорить.", "ready_to_talk": "Сейчас я готов поговорить."}.get(
            action, CHAPTERS[state["chapter"]]["opening"])
        state["refs"]["opening"] = event_id
        return _event_info("opening", line, causes=(state["refs"]["entry"],))
    if action == "offer_figures":
        state.update(phase="figure_consent", consent="requested",
                     offered_roles=list(CHAPTERS[state["chapter"]]["roles"]))
        state["refs"]["offer"] = event_id
        return _event_info("offer", CHAPTERS[state["chapter"]]["offer"],
                           causes=(state["refs"].get("opening"), state["refs"].get("resume")),
                           outcome={"offered_roles": state["offered_roles"]})
    if action == "agree_figures":
        state.update(phase="nomination", consent="granted")
        state["refs"]["consent"] = event_id
        return _event_info("consent", "Да, давайте попробуем с фигурами.", causes=(state["refs"]["offer"],))
    if action == "no_figures":
        state.update(phase="question", consent="declined")
        _release(state)
        state["refs"]["question_context"] = event_id
        return _event_info("consent", "Давайте поговорим без фигур.", causes=(state["refs"]["offer"],),
                           outcome={"figures": False})
    if action.startswith("toggle_"):
        role = action.removeprefix("toggle_")
        if role in state["nomination_draft"]:
            state["nomination_draft"].remove(role)
        else:
            state["nomination_draft"].append(role)
        return _event_info("selection", causes=(state["refs"]["consent"],),
                           outcome={"roles": state["nomination_draft"]})
    if action in {"nominate", "submit_nomination"}:
        nominees = _nomination(state, state["nomination_draft"] if action == "submit_nomination" else p.get("roles"),
                               p.get("labels"), p.get("figure_ids"))
        state.update(phase="role_confirmation", nomination=nominees,
                     nomination_draft=[row["role_id"] for row in nominees.values()])
        state["refs"]["nomination"] = event_id
        return _event_info("nominate", "Предлагаю роли: " + ", ".join(row["label"] for row in nominees.values()) + ".",
                           causes=(state["refs"]["consent"],), outcome={"nomination": nominees},
                           source="USER" if p.get("labels") else SOURCE)
    if action in {"accept_role", "decline_role"}:
        fid = p.get("figure_id", actor)
        if fid != actor:
            raise WorldError("Ответить может только приглашённый представитель.")
        row = state["nomination"][fid]
        accepted = action == "accept_role"
        binding_id = None
        row["status"] = "accepted" if accepted else "declined"
        if accepted:
            binding_id = f"B-{event_id}-{fid}"
            state["roles"][fid] = {
                **row, "id": binding_id, "accepted_at": event_id,
                "nominated_at": state["refs"]["nomination"], "meeting": "W1",
            }
            state["figures"][fid].update(role_id=row["role_id"], label=row["label"], binding_id=binding_id)
        if all(nominee["status"] != "nominated" for nominee in state["nomination"].values()):
            state["phase"] = "placement" if state["roles"] else "question"
            state["refs"]["question_context"] = event_id
        return _event_info("assign" if accepted else "role_declined",
                           "Я принимаю эту роль." if accepted else "Я пропущу эту роль.",
                           causes=(state["refs"]["nomination"],), role_binding_id=binding_id,
                           outcome={"figure_id": fid, "role_id": row["role_id"], "accepted": accepted})
    raise AssertionError(action)


def _apply_placement(state: dict, action: str, p: dict, event_id: str) -> dict:
    if state["consent"] != "granted":
        raise WorldError("Постановка доступна только при действующем согласии.")
    if action == "change_cast":
        released = _release(state)
        state["phase"] = "nomination"
        state["refs"]["question_context"] = event_id
        return _event_info("release", "Прежние роли сняты. Новый состав требует нового назначения.",
                           causes=(state["refs"].get("nomination"),), outcome={"released_bindings": released})
    if action == "preview_placement":
        pose = validate_placement(state, p.get("figure_id"), p.get("x"), p.get("z"), p.get("yaw"))
        fid = pose["figure_id"]
        if pose["reason"] is None:
            state["placement"] = pose
            state["refs"]["preview"] = event_id
        else:
            state["placement"] = None
            state["refs"].pop("preview", None)
        return _event_info("placement_preview" if pose["reason"] is None else "placement_rejected",
                           pose["reason"] or "", causes=(state["roles"][fid]["accepted_at"],), outcome=pose)
    pose = state["placement"]
    fid = pose["figure_id"]
    if p.get("figure_id", fid) != fid:
        raise WorldError("Подтверждать или отменять можно только текущую примерку.")
    cause = state["refs"].pop("preview")
    state["placement"] = None
    if action == "cancel_placement":
        return _event_info("placement_canceled", causes=(cause,), outcome={"figure_id": fid})
    if action != "confirm_placement":
        raise AssertionError(action)
    verified = validate_placement(state, fid, pose["x"], pose["z"], pose["yaw"])
    if verified["reason"] is not None:
        raise WorldError(verified["reason"])
    old_pose = deepcopy(state["figures"][fid])
    state["figures"][fid].update(x=pose["x"], z=pose["z"], yaw=pose["yaw"], placed=True)
    state["refs"][f"placement_{fid}"] = event_id
    if state["phase"] == "placement" and all(state["figures"][item]["placed"] for item in state["roles"]):
        state["phase"] = "feedback_invite"
    return _event_info("placement_confirmed", "Положение подтверждено.",
                       causes=(cause, state["roles"][fid]["accepted_at"]),
                       outcome={**pose, "before": old_pose, "after": state["figures"][fid]})


def _apply_feedback(state: dict, action: str, p: dict, event_id: str, actor: str) -> dict:
    if action == "skip_role_feedback":
        state["phase"] = "question"
        state["refs"]["question_context"] = event_id
        return _event_info("feedback_choice", "Продолжим без отчёта заместителя.",
                           causes=(state["refs"].get("nomination"),))
    if action == "invite_observation":
        fid = p.get("figure_id")
        if fid is None:
            fid = next(row["payload"]["figure_id"] for row in available_actions(state) if row["id"] == action)
        if type(fid) is not str or fid not in state["roles"] or not state["figures"][fid]["placed"]:
            raise WorldError("Наблюдать может только принявший роль и поставленный представитель.")
        state.update(phase="feedback", feedback_actor=fid)
        state["refs"]["feedback_invite"] = event_id
        return _event_info("feedback_invite", "Что ты можешь заметить о своём положении здесь?",
                           causes=(state["refs"][f"placement_{fid}"],), outcome={"figure_id": fid})
    if action in {"observe", "decline_observation"}:
        role = state["roles"].get(actor)
        if role is None or state["consent"] != "granted" or not state["figures"][actor]["placed"]:
            raise WorldError("Роль больше не вправе отвечать.")
        state["feedback_actor"] = None
        cause = state["refs"]["feedback_invite"]
        if action == "decline_observation":
            state["phase"] = "question"
            state["refs"]["question_context"] = event_id
            return _event_info("feedback_declined", "Я пропущу ответ.", causes=(cause,), role_binding_id=role["id"])
        others = [fid for fid in FIGURE_IDS if fid != actor and fid in state["roles"] and state["figures"][fid]["placed"]]
        other = next((fid for fid in others if state["roles"][fid]["role_id"] == "self"), None)
        other = other or (others[0] if others else None)
        pose = state["figures"][actor]
        measurement = (
            relation(state, actor, other) if other is not None else
            {"figure_id": actor, "x": pose["x"], "z": pose["z"], "yaw": pose["yaw"]}
        )
        if other is not None:
            line = f"Между мной и другой фигурой — {measurement['distance']:.2f} м."
        else:
            line = f"Моя фигура стоит в точке ({pose['x']:.2f}; {pose['z']:.2f}) м."
        state["latest_observation"] = {"event_id": event_id, "measurement": measurement, "evaluation": None}
        state["phase"] = "feedback_response"
        return _event_info("observation", line, causes=(cause, *(
            () if other is None else (state["refs"][f"placement_{other}"],))),
            role_binding_id=role["id"], outcome=measurement)
    status, line = {
        "accept_observation": ("accepted", "Да, я вижу это так."),
        "reject_observation": ("rejected", "Нет, я не согласен с этим наблюдением."),
        "skip_observation": ("unanswered", ""),
    }[action]
    state["latest_observation"]["evaluation"] = status
    state["phase"] = "question"
    state["refs"]["question_context"] = event_id
    return _event_info("observation_evaluation", line, causes=(state["latest_observation"]["event_id"],),
                       outcome={"evaluation": status})


def _apply_discussion(state: dict, action: str, p: dict, event_id: str) -> dict:
    data = CHAPTERS[state["chapter"]]
    if action in {"question_a", "question_b", "custom_question"}:
        condition = {"question_a": "A", "question_b": "B", "custom_question": "USER"}[action]
        line = p.get("line", data.get(condition, ""))
        state["question"] = {"event_id": event_id, "line": line, "condition": condition}
        state["phase"] = "letter_choice" if state["chapter"] == "S05" else "reaction"
        return _event_info("question", line, causes=(state["refs"].get("question_context"),),
                           outcome={"condition": condition})
    if action in {"ask", "hold", "name_boundary", "decline_exercise"}:
        line = {
            "ask": "Скажите, что произошло? Я хочу услышать объяснение.",
            "hold": "Я пока не готов считать, что знаю причину.",
            "name_boundary": "Если я говорю «стоп», мы прекращаем и отдельно договариваемся о продолжении.",
            "decline_exercise": "Я не хочу продолжать упражнение.",
        }[action]
        state["reaction"] = {"action": action, "intention": action, "event_id": event_id}
        state["phase"] = "answer" if action == "ask" else "space"
        outcome = {"intention": action}
        if action == "decline_exercise":
            state.update(phase="close", consent="declined")
            outcome["released_bindings"] = _release(state)
        if state["chapter"] == "S01":
            state["facts"]["lateness_question"] = "asked" if action == "ask" else "open"
        return _event_info("decision", line, causes=(state["question"]["event_id"],), outcome=outcome)
    if action == "acknowledge_lateness":
        state["phase"] = "space"
        state["facts"]["lateness_question"] = "acknowledged_reason_unknown"
        state["refs"]["answer"] = event_id
        return _event_info("answer", "Я опоздала. Мне стоило предупредить. Точной причины сейчас не назову.",
                           causes=(state["reaction"]["event_id"],))
    if action == "keep_placement":
        state["phase"] = "close"
        state["refs"]["keep"] = event_id
        causes = (state["refs"].get("answer"), (state["reaction"] or {}).get("event_id"),
                  *(state["refs"].get(f"placement_{fid}") for fid in FIGURE_IDS if fid in state["roles"]))
        return _event_info("space_decision", causes=causes,
                           outcome={"poses_retained": bool(state["roles"]), "figures": state["figures"]})
    if action == "close_meeting":
        outcome = _close(state, allow_return=bool(_valid_memory_sources(state)))
        state["refs"]["close"] = event_id
        return _event_info("close", "Встреча окончена. Роли сняты.",
                           causes=(state["refs"].get("keep"), (state["reaction"] or {}).get("event_id"),
                                   state["refs"].get("letter_choice")), outcome=outcome)
    raise AssertionError(action)


def _interrupt(state: dict, action: str, event_id: str) -> dict:
    context = (state["question"] or {}).get("event_id") or state["refs"].get("opening") or state["refs"].get("entry")
    if action == "finish":
        outcome = _close(state, allow_return=False)
        state["refs"]["close"] = event_id
        state["reaction"] = {"action": action, "intention": action, "event_id": event_id}
        if state["chapter"] == "S01" and "lateness_question" not in state["facts"]:
            state["facts"]["lateness_question"] = "open"
        return _event_info("decision", "На сегодня я закончу.", causes=(context,), outcome=outcome)
    if action in {"pause", "stop"}:
        prior_phase = state["phase"]
        stopped = action == "stop"
        state.update(phase="stopped" if stopped else "paused", paused_from=prior_phase,
                     meeting_status="stopped" if stopped else "paused",
                     consent="revoked" if stopped else "suspended", return_eligible=False)
        released = _release(state)
        state["reaction"] = {"action": action, "intention": action, "event_id": event_id}
        state["refs"]["interruption"] = event_id
        if state["chapter"] == "S01" and "lateness_question" not in state["facts"]:
            state["facts"]["lateness_question"] = "open"
        if stopped:
            state["facts"]["stop_signal"] = True
        line = "Стоп. Я не хочу продолжать это упражнение." if stopped else "Сделаем паузу. Я сам скажу, когда продолжить."
        return _event_info("decision", line, causes=(context,),
                           outcome={"intention": action, "released_bindings": released})
    if action in {"resume", "resume_exercise"}:
        previous = state["paused_from"]
        state.update(phase=previous if previous in {"entry", "not_ready"} and action == "resume" else "contract",
                     meeting_status="active", consent="not_requested", paused_from=None, offered_roles=[],
                     question=None, latest_observation=None, reaction=None)
        state["resume_count"] += 1
        state["refs"]["resume"] = event_id
        if state["chapter"] == "S02":
            state["facts"]["stop_signal"] = False
        return _event_info("resume_consent", "Я согласен снова обсудить, как продолжить.",
                           causes=(state["refs"]["interruption"],), outcome={"new_role_consent_required": True})
    raise AssertionError(action)


_LETTER_ACTIONS = {"keep_blank", "write_letter", "seal_letter", "delete_letter", "keep_letter"}


def _apply_letter(state: dict, action: str, p: dict, event_id: str, *, replaying: bool) -> dict:
    objects = state["objects"]
    if action == "keep_blank":
        objects["sheet"] = _item("blank_kept", "client")
        kind, object_id, line = "letter_choice", "sheet", "Я оставлю лист пустым."
    elif action == "write_letter":
        objects["sheet"] = _item("draft", "client")
        if not replaying:
            state["private"] = {"letter": {"text": p["text"], "branch_id": state["branch_id"]}}
        kind, object_id, line = "letter_choice", "sheet", "Я напишу это для себя."
    elif action == "seal_letter":
        objects.update(sheet=_item("sealed", "envelope"), envelope=_item("sealed", "client"))
        kind, object_id, line = "letter_choice", "envelope", "Я запечатаю лист. Читать его не нужно."
    elif action == "delete_letter":
        objects.update(sheet=_item("deleted", None), envelope=_item("available", "table"))
        state["private"] = {}
        kind, object_id, line = "letter_choice", "sheet", "Я уберу свой черновик."
    elif action == "keep_letter":
        state["phase"] = "close"
        kind, object_id, line = "decision", "sheet", "Оставим текст вне разговора."
    else:
        raise AssertionError(action)
    cause = state["refs"].get("letter_choice", state["question"]["event_id"])
    state["refs"]["letter_choice"] = event_id
    return _event_info(kind, line, causes=(cause,), object_id=object_id,
                       outcome={"status": objects[object_id]["status"]}, source="USER" if action == "write_letter" else SOURCE)


def _apply_world(state: dict, action: str, p: dict, event_id: str) -> dict:
    phase = state["phase"]
    chapter = state["chapter"]
    refs = state["refs"]
    objects = state["objects"]
    if action == "advance_world":
        if chapter == "S06" and phase == "repeat_ready":
            fact = state["world_schedule"][3]
            state.update(world_id="W4", phase="repeat_choice", meeting_status="done")
            state["facts"].update(fact["facts"], world_id="W4", guide_present=False)
            refs["W4"] = event_id
            return _event_info("world", fact["line"], outcome={"world_fact": fact},
                               viewer_ids=("client", "staff", "observer"))
        if state["world_id"] == "W1":
            fact = state["world_schedule"][1]
            state.update(world_id="W2", phase="outside_choice", consent="ended", paused_from=None)
            state["facts"].update(fact["facts"], world_id="W2", guide_present=False)
            if chapter == "S01":
                objects["time_card"] = _item("schedule_changed", "notice_board")
            refs["W2"] = event_id
            return _event_info("world", fact["line"], outcome={"world_fact": fact},
                               viewer_ids=("client", "staff", "observer"),
                               object_id="time_card" if chapter == "S01" else None)
        fact = state["world_schedule"][2]
        state.update(world_id="W3", phase="return_available", return_permission="not_requested",
                     meeting_status="return_available")
        state["facts"].update(fact["facts"], world_id="W3", guide_present=False)
        refs["W3"] = event_id
        return _event_info("world", fact["line"], outcome={"world_fact": fact}, viewer_ids=ROOM_VIEWERS)
    if action == "contact":
        objects["request"] = _item("submitted", "channel")
        state["facts"]["request_attempted"] = True
        state["phase"] = "delivery_check"
        refs["outside_choice"] = event_id
        return _event_info("outside_decision", "Прошу сообщить, когда ждать уточнения.",
                           causes=(refs["W2"],), object_id="request", viewer_ids=("client",),
                           outcome={"intention": action, "request_submitted": True, "delivery_known": False})
    if action == "check_delivery":
        received = state["facts"]["channel_available"]
        state["phase"] = "outside_done"
        state["facts"]["request_received"] = received
        state["facts"]["delivery_checked"] = True
        if received:
            objects["request"] = _item("received", "staff")
            objects["receipt"] = _item("received", "client")
            source = _find(state, refs["outside_choice"])
            return _event_info("receipt", "Запрос получен. Время пока не подтверждено.",
                               causes=(refs["outside_choice"], refs["W2"]), object_id="receipt",
                               viewer_ids=("client", "staff"), actor_id="staff",
                               outcome={"received": True, "time_confirmed": False,
                                        "delivered_request": {"event_id": source["id"], "line": source["line"]}})
        objects["request"] = _item("undelivered", "client")
        return _event_info("undelivered", "Канал недоступен. Запрос не доставлен.",
                           causes=(refs["outside_choice"], refs["W2"]), object_id="request",
                           viewer_ids=("client",), outcome={"received": False, "time_confirmed": False})
    if phase == "outside_choice":
        state["phase"] = "outside_done"
        refs["outside_choice"] = event_id
        line = {
            "wait": "Я пока подожду.", "abstain": "Я не выбираю действие.",
            "decline_repeat": "Нет, сейчас я не хочу возвращаться к упражнению.",
            "defer_repeat": "Я оставлю предложение без ответа.",
            "consider_repeat": "Можно обсудить предложение. Это ещё не согласие на упражнение.",
            "leave_letter": "Я оставлю лист там, где он есть.",
            "retrieve_letter": "Я хочу взять свой лист, не читая его вслух.",
        }[action]
        if action == "retrieve_letter":
            name = "envelope" if objects["sheet"]["status"] == "sealed" else "sheet"
            objects[name]["holder"] = "client"
        return _event_info("outside_decision", line, causes=(refs["W2"],),
                           viewer_ids=("client",), outcome={"intention": action})
    if action == "enter_return":
        state.update(phase="return_consent", meeting_status="return_active")
        state["facts"]["guide_present"] = True
        refs["return_entry"] = event_id
        return _event_info("return_entry", "Согласен на новую встречу. Можем отдельно решить, возвращаться ли к прошлой фразе.",
                           causes=(refs["W3"],), viewer_ids=ROOM_VIEWERS)
    if action == "skip_return":
        state.update(phase="repeat_ready" if chapter == "S06" else "done",
                     meeting_status="done", return_permission="not_entered")
        return _event_info("return_declined", "Я не возвращаюсь к встрече.", causes=(refs["W3"],))
    if action == "permit_memory":
        sources = _valid_memory_sources(state)
        target = p.get("event_id", sources[-1]["id"])
        if not any(row["id"] == target for row in sources):
            raise WorldError("Нельзя разрешить цитату из будущего, чужой ветки или закрытой роли.")
        state.update(phase="return_recall", return_permission="granted")
        refs.update(memory_target=target, memory_permission=event_id)
        return _event_info("memory_consent", "Разрешаю вернуться к выбранной фразе.",
                           causes=(refs["return_entry"],), outcome={"permission": "granted"})
    if action == "decline_memory":
        state.update(phase="return_close", return_permission="declined", memory=None)
        refs.pop("memory_target", None)
        return _event_info("memory_consent", "Я не хочу возвращаться к прошлой фразе.",
                           causes=(refs["return_entry"],), outcome={"permission": "declined"})
    if action == "recall":
        if state["return_permission"] != "granted":
            raise WorldError("Нет согласия на воспоминание.")
        source = _find(state, refs["memory_target"])
        memory = {"event_id": source["id"], "ordinal": source["ordinal"],
                  "actor_id": source["actor_id"], "line": source["line"]}
        state.update(phase="return_close", memory=memory)
        return _event_info("recall", CHAPTERS[chapter]["recall"],
                           causes=(refs["return_entry"], refs["memory_permission"]), memory_refs=(source["id"],),
                           outcome={"memory": memory}, quote=source["line"])
    if action == "end_return":
        state.update(phase="repeat_ready" if chapter == "S06" else "done", meeting_status="done")
        state["facts"]["guide_present"] = False
        return _event_info("close", "Новая встреча окончена.", causes=(refs["return_entry"],))
    raise AssertionError(action)


_CONSENT_ACTIONS = {
    "begin", "note_lateness", "opening", "not_ready", "ready_to_talk", "offer_figures",
    "agree_figures", "no_figures", "nominate", "submit_nomination", "accept_role", "decline_role",
}
_PLACEMENT_ACTIONS = {"preview_placement", "confirm_placement", "cancel_placement", "change_cast"}
_FEEDBACK_ACTIONS = {
    "invite_observation", "skip_role_feedback", "observe", "decline_observation",
    "accept_observation", "reject_observation", "skip_observation",
}
_DISCUSSION_ACTIONS = {
    "question_a", "question_b", "custom_question", "ask", "hold", "acknowledge_lateness",
    "keep_placement", "close_meeting", "name_boundary", "decline_exercise",
}


def _commit(state: dict, action: str, p: dict, actor: str, *, replaying: bool = False) -> dict:
    before = _snapshot(state)
    command = {} if action == "write_letter" else deepcopy(p)
    event_id = _event_id(state, action, command)
    viewers_before = tuple(fid for fid in FIGURE_IDS if fid in state["roles"])
    if action in _CONSENT_ACTIONS or action.startswith("toggle_"):
        info = _apply_consent(state, action, p, event_id, actor)
    elif action in _PLACEMENT_ACTIONS:
        info = _apply_placement(state, action, p, event_id)
    elif action in _FEEDBACK_ACTIONS:
        info = _apply_feedback(state, action, p, event_id, actor)
    elif action in _DISCUSSION_ACTIONS:
        info = _apply_discussion(state, action, p, event_id)
    elif action in {"pause", "stop", "resume", "resume_exercise", "finish"}:
        info = _interrupt(state, action, event_id)
    elif action in _LETTER_ACTIONS:
        info = _apply_letter(state, action, p, event_id, replaying=replaying)
    elif action in chapter_rules.LABELS:
        info = _event_info(**chapter_rules.transition(state, action, event_id))
    else:
        info = _apply_world(state, action, p, event_id)
    speaker = info.pop("actor_id", actor)
    if "line" in p:
        info.update(line=p["line"], source="USER")
    if info["line"] and speaker not in {"system", "staff"} and state["world_id"] == "W1" and info["kind"] not in {
        "entry", "placement_confirmed", "placement_rejected", "release",
    }:
        state["last_spoken"] = {"event_id": event_id, "actor_id": speaker, "line": info["line"]}
    if action == "finish":
        state["closing_line"] = deepcopy(state["last_spoken"])
        info["outcome"]["last_line"] = deepcopy(state["closing_line"])
    if state["world_id"] == "W1" and state["meeting_status"] in {"closed", "stopped", "paused"}:
        state["facts"]["guide_present"] = False
    elif action in {"resume", "resume_exercise"}:
        state["facts"]["guide_present"] = True
    next_actions = available_actions(state)
    state["active_actor"] = next_actions[0]["actor_id"] if next_actions else None
    # Released representatives see the release itself, never a later note. A
    # new binding cannot read it via observe because its binding ID differs.
    if "viewer_ids" not in info and info["outcome"] and "released_bindings" in info["outcome"]:
        info["viewer_ids"] = ROOM_VIEWERS + viewers_before
    _emit(state, event_id, action, before, speaker, phase=before["phase"], **info)
    state["commands"].append({"action": action, "payload": command, "event_id": event_id})
    return state


def reduce(state: dict, action: str, payload: dict | None = None) -> dict:
    """Apply one authorized command without mutating its input, or raise WorldError."""
    try:
        if (type(state) is not dict or state.get("schema_version") != SCHEMA_VERSION
                or state.get("story_version") != STORY_VERSION or state.get("content_hash") != _state_hash(state)):
            raise WorldError("Подпись исходного состояния PF5 не совпала.")
    except WorldError:
        raise
    except (TypeError, ValueError, UnicodeError) as exc:
        raise WorldError("Некорректное исходное состояние PF5.") from exc
    params, actor = _prepare_payload(state, action, payload)
    try:
        canonical(params)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise WorldError("Параметры должны быть допустимыми JSON-данными.") from exc
    new = _commit(deepcopy(state), action, params, actor)
    _set_hash(new)
    return new


def _frame_index(state: dict, frame: int | str | None) -> int:
    if frame is None:
        return len(state["events"])
    if type(frame) is str:
        return _find(state, frame)["ordinal"]
    if type(frame) is not int or not 0 <= frame <= len(state["events"]):
        raise WorldError("Этот кадр не относится к доступной истории.")
    return frame


def project(state: dict, frame: int | str | None = None) -> dict:
    """Detached operator projection of an exact past frame; never includes private text."""
    index = _frame_index(state, frame)
    if index == 0:
        snapshot, current = state["t0"], None
    else:
        current = state["events"][index - 1]
        snapshot = current["snapshot"]
    result = deepcopy(snapshot)
    result.update(
        case_id=state["case_id"], story_version=state["story_version"], schema_version=state["schema_version"],
        run_id=state["run_id"], branch_id=state["branch_id"], frame=index,
        current_event_id=current["id"] if current else None,
        events=deepcopy(state["events"][:index]),
        actions=available_actions(state) if index == len(state["events"]) else [],
    )
    return result


def _visible_facts(snapshot: dict, actor_id: str) -> dict:
    facts = snapshot["facts"]
    world = snapshot["world_id"]
    if actor_id == "staff":
        if world != "W2":
            return {"world_id": world}
        return {key: facts[key] for key in ("world_id", "schedule_changed", "contradictory_schedule",
                                           "official_time", "request_received", "time_confirmed",
                                           "repeat_offer", "sheet_access_offered") if key in facts}
    if actor_id in FIGURE_IDS:
        return {"world_id": world, "consent": snapshot["consent"]} if actor_id in snapshot["roles"] else {}
    if actor_id in {"guide", "observer"} and world != "W1":
        return {key: facts[key] for key in ("world_id", "guide_present", "return_window",
                                           "schedule_changed", "contradictory_schedule",
                                           "official_time", "repeat_offer", "sheet_access_offered") if key in facts
                and (actor_id == "observer" or key in {"world_id", "guide_present", "return_window"})}
    return dict(facts)


_REPRESENTATIVE_EVENTS = {
    "assign", "placement_preview", "placement_rejected", "placement_confirmed", "placement_canceled",
    "feedback_invite", "observation", "feedback_declined", "observation_evaluation", "question",
}


def observe(state: dict, actor_id: str, frame: int | str | None = None) -> dict:
    """Return only actor-visible facts, history and actions; no document/profile, condition or draft.

    The dialogue adapter still selects its slot-specific allowlist, including up
    to four eligible public utterances, from this broader actor observation.
    """
    if type(actor_id) is not str or actor_id not in ACTORS:
        raise WorldError("Неизвестный участник наблюдения.")
    index = _frame_index(state, frame)
    snapshot = state["events"][index - 1]["snapshot"] if index else state["t0"]
    representative = actor_id in FIGURE_IDS
    binding = snapshot["roles"].get(actor_id) if representative else None
    visible = []
    for event in state["events"][:index]:
        if actor_id not in event["viewer_ids"]:
            continue
        if representative and (binding is None or event["viewer_bindings"].get(actor_id) != binding["id"]
                               or event["type"] not in _REPRESENTATIVE_EVENTS):
            continue
        event_view = {key: event[key] for key in ("id", "ordinal", "phase", "world_id", "actor_id", "type", "line")}
        event_view["facts"] = _visible_facts(event["snapshot"], actor_id)
        if event["type"] == "recall":
            event_view["memory"] = deepcopy(event["outcome"]["memory"])
        elif event["type"] == "receipt":
            event_view["delivered_request"] = deepcopy(event["outcome"]["delivered_request"])
        visible.append(event_view)
    actions = [] if index != len(state["events"]) or actor_id == "observer" else [
        {"id": row["id"], "label": row["label"]} for row in available_actions(state) if row["actor_id"] == actor_id
    ]
    result = {
        "actor_id": actor_id, "phase": snapshot["phase"], "world_id": snapshot["world_id"],
        "facts": _visible_facts(snapshot, actor_id), "events": visible, "actions": actions,
    }
    if snapshot["world_id"] == "W1" and (actor_id in ROOM_VIEWERS or binding is not None):
        room_roles = {fid: {"role_id": row["role_id"], "label": row["label"]}
                      for fid, row in snapshot["roles"].items()}
        result["figures"] = {
            fid: {key: row[key] for key in ("x", "z", "yaw", "placed")}
            for fid, row in snapshot["figures"].items() if row["placed"]
        }
        if not representative:
            result["roles"] = room_roles
        else:
            result["role"] = room_roles[actor_id]
            result["role_binding_id"] = binding["id"]
    if actor_id == "client":
        result["objects"] = deepcopy(snapshot["objects"])
    elif actor_id == "staff" and snapshot["world_id"] == "W2":
        result["objects"] = {
            "request": deepcopy(snapshot["objects"]["request"])
            if snapshot["facts"]["request_received"] else _item("absent", None)
        }
    return result


def read_private_letter(state: dict, actor_id: str) -> str | None:
    """Separate operator surface for a client's own draft. Never call for a model."""
    if actor_id != "client":
        raise WorldError("Прочитать черновик может только его автор.")
    letter = state.get("private", {}).get("letter")
    if (letter and letter["branch_id"] == state["branch_id"]
            and state["objects"]["sheet"]["status"] in {"draft", "sealed"}):
        return letter["text"]
    return None

