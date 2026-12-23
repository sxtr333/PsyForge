"""Distinct authored mechanics for the later PF5 chapters.

The host reducer validates actions, owns ledger hashes and consent, and
commits the returned outcome as the only source of world consequences.
"""
from __future__ import annotations

from copy import deepcopy


CHAPTERS = {
    "S03": {
        "title": "Решение комиссии",
        "roles": ("self", "decision", "support", "distance"),
        "setup": "Комиссия отказала в выходе за пределы отделения. Решение фиксировано. Подробности кризиса не воспроизводятся.",
        "opening": "Я хотел поставить на наших встречах точку.",
        "offer": "Можно обсудить выбор, поставить фигуры либо закончить встречу. Решение комиссии от этого не изменится.",
        "A": "Что именно решено комиссией, а о чём пока ничего не сказано?",
        "B": "Хочешь сам выбрать, с кем обсудить дальнейшие шаги?",
        "outside": "В отделении предложена встреча с сотрудником команды. Она доступна независимо от участия в упражнении.",
        "recall": "Можно вернуться к твоей точной фразе о поддержке, только если ты согласен.",
    },
    "S04": {
        "title": "Ответственность",
        "roles": ("self", "responsibility", "distance", "choice"),
        "setup": "Обсуждаются последствия причинённого вреда. Потерпевшая в комнате отсутствует. Никто не говорит за неё.",
        "opening": "Я могу объяснить, что со мной было. Достаточно ли этого?",
        "offer": "Можно обсудить только собственные действия или отказаться. Мы не разыгрываем событие и не говорим за другого человека.",
        "A": "Какие поступки зависели от тебя?",
        "B": "Какую часть разговора ты готов начать сам?",
        "outside": "Команда предлагает вернуться к разговору об ответственности. Участник может согласиться или оставить вопрос открытым.",
        "recall": "Разрешишь вернуться к тому, что ты сказал от своего имени?",
    },
    "S06": {
        "title": "Разговор по собственной инициативе",
        "roles": ("self", "mentor", "choice", "commitment"),
        "setup": "Два сотрудника дали разные объяснения одного правила. Ведущая ещё не говорила. Следующий шаг выбирает участник.",
        "opening": "Мне кажется, со мной опять нечестны.",
        "offer": "Хочешь обозначить здесь разные объяснения фигурами? Это необязательно.",
        "A": "Какое из двух объяснений можно проверить?",
        "B": "Кому и когда ты сам хотел бы задать вопрос?",
        "outside": "У наставника появилось свободное время. Он не знает, о чём говорили в кабинете.",
        "recall": "Хочешь вернуться к тому, что решил сам и что действительно произошло?",
    },
}

ROLE_LABELS = {
    "decision": "Решение комиссии", "support": "Поддержка",
    "responsibility": "Ответственность", "mentor": "Образ наставника",
}

LABELS = {
    "initiative_first": "Попросить разъяснение самому",
    "wait_first": "Оставить вопрос без обращения",
    "request_support": "Выбрать разговор с командой",
    "defer_support": "Отложить выбор поддержки",
    "contact_team": "Обратиться к сотруднику",
    "decline_support": "Не обращаться к команде",
    "own_action": "Назвать своё действие",
    "explain_only": "Отделить своё объяснение",
    "self_judgment": "Высказать самоосуждение",
    "name_action_outside": "Назвать собственный поступок",
    "defer_responsibility": "Не обсуждать это сейчас",
    "plan_initiative": "Сформулировать следующий шаг",
    "leave_initiative_open": "Оставить следующий шаг открытым",
    "propose_talk": "Предложить разговор наставнику",
    "wait_for_mentor": "Не предлагать разговор",
    "accept_time": "Согласиться на предложенное время",
    "decline_time": "Не согласовывать время",
    "attend_talk": "Прийти на разговор",
    "miss_talk": "Не прийти на разговор",
    "repeat_initiative": "Самому запросить уточнение",
    "repeat_wait": "Не обращаться в этот раз",
    "end_study": "Завершить без повторного испытания",
}

GUIDE_LINE = {
    "request_support": "Я хочу выбрать сотрудника, с которым смогу обсудить дальнейшие шаги.",
    "defer_support": "Я пока не выбираю, с кем говорить.",
    "own_action": "Я отвечаю за то, какой поступок совершил. Объяснение не снимает этой ответственности.",
    "explain_only": "Я могу объяснить свою реакцию, но пока не готов говорить о своём выборе.",
    "self_judgment": "Мне стыдно и я осуждаю себя. Я пока не назвал конкретного поступка.",
    "plan_initiative": "Когда будет возможность, я сам предложу обсудить правило.",
    "leave_initiative_open": "Пока не решаю, буду ли я предлагать разговор.",
}

DISCUSSION = {
    "S03": ("request_support", "defer_support"),
    "S04": ("own_action", "explain_only", "self_judgment"),
    "S06": ("plan_initiative", "leave_initiative_open"),
}
OUTSIDE = {
    "S03": ("contact_team", "decline_support"),
    "S04": ("name_action_outside", "defer_responsibility"),
    "S06": ("propose_talk", "wait_for_mentor"),
}
EXTRA_PHASES = {
    "unprompted": ("initiative_first", "wait_first"),
    "talk_time": ("accept_time", "decline_time"),
    "talk_visit": ("attend_talk", "miss_talk"),
    "repeat_ready": ("advance_world", "end_study"),
    "repeat_choice": ("repeat_initiative", "repeat_wait"),
}


def schedule(chapter: str, seed: int) -> list[dict]:
    data = CHAPTERS[chapter]
    if chapter == "S03":
        one = {"board_refusal": True, "decision_immutable": True, "support_available": True}
        two = {"support_available": True}
    elif chapter == "S04":
        one = {"other_person_absent": True, "dialogue_content_requires_human_review": True}
        two = {"other_person_absent": True, "team_offer": True}
    else:
        one = {"rules_conflict": True, "guide_prompt_before_first_action": False, "explanation_verified": None}
        two = {"mentor_slot_available": True, "invitation_sent": False, "time_agreed": False, "talk_held": False}
    steps = [
        {"id": "W1", "line": data["setup"], "facts": one},
        {"id": "W2", "line": data["outside"], "facts": two},
        {"id": "W3", "line": "Доступно новое окно встречи. Участие и возврат к фразе не предполагаются.",
         "facts": {"return_window": True}},
    ]
    if chapter == "S06":
        steps.append({"id": "W4", "line": "Спустя несколько дней сотрудники по-разному объяснили другое правило. Новых указаний ведущей нет.",
                      "facts": {"repeat_probe_available": True, "new_prompt_for_repeat": False}})
    return deepcopy(steps)


def transition(state: dict, action: str, eid: str) -> dict:
    """Only chapter-specific actions; base room/roles handled by the host."""
    refs = state["refs"]
    facts = state["facts"]
    chapter = state["chapter"]
    if action == "end_study":
        state["phase"] = "done"
        return {"kind": "decision", "line": "Повторное испытание пропущено по выбору участника.",
                "causes": (refs.get("W3"),), "outcome": {"repeated_test": "not_observed"}}
    if action in EXTRA_PHASES["unprompted"]:
        state["phase"] = "before_meeting"
        facts["first_initiative"] = action == "initiative_first"
        return {"kind": "decision", "line": "Я сам хочу спросить, какое правило действует."
                if action == "initiative_first" else "Пока никого не спрашиваю.",
                "causes": (refs.get("W1"),), "outcome": {"initiative": facts["first_initiative"], "unprompted": True}}
    if action in DISCUSSION[chapter]:
        state["reaction"] = {"action": action, "intention": action, "event_id": eid}
        state["phase"] = "space"
        return {"kind": "decision", "line": GUIDE_LINE[action],
                "causes": (state["question"]["event_id"],), "outcome": {"intention": action}}
    if action in OUTSIDE[chapter]:
        refs["outside_choice"] = eid
        state["phase"] = "outside_done"
        line = {
            "contact_team": "Я обращусь к сотруднику команды. Это не меняет решение комиссии.",
            "decline_support": "Я не обращаюсь за этим разговором сейчас.",
            "name_action_outside": "Я готов говорить о собственном поступке. За другого человека не отвечаю.",
            "defer_responsibility": "Я не обсуждаю это сейчас.",
            "propose_talk": "Можно договориться о разговоре, чтобы сверить объяснения?",
            "wait_for_mentor": "Сейчас я сам разговор не предлагаю.",
        }[action]
        if chapter == "S03":
            facts["support_requested"] = action == "contact_team"
        elif chapter == "S06":
            facts["invitation_sent"] = action == "propose_talk"
            if facts["invitation_sent"]:
                state["phase"] = "talk_time"
        return {"kind": "outside_decision", "line": line, "causes": (refs["W2"],),
                "outcome": {"intention": action}}
    if action in EXTRA_PHASES["talk_time"]:
        refs["talk_time"] = eid
        facts["time_agreed"] = action == "accept_time"
        state["phase"] = "talk_visit" if facts["time_agreed"] else "outside_done"
        return {"kind": "decision", "line": "Да, это время мне подходит."
                if facts["time_agreed"] else "Я пока не согласовываю время.",
                "causes": (refs["outside_choice"],), "outcome": {"agreed": facts["time_agreed"]}}
    if action in EXTRA_PHASES["talk_visit"]:
        held = action == "attend_talk"
        facts["talk_held"] = held
        state["phase"] = "outside_done"
        return {"kind": "talk_held" if held else "talk_missed",
                "line": "Энди пришёл; разговор состоялся. Правило не стало проверенным фактом автоматически."
                if held else "В согласованное время Энди не пришёл. Разговор не состоялся.",
                "causes": (refs["talk_time"], refs["outside_choice"]), "outcome": {"held": held}}
    if action in EXTRA_PHASES["repeat_choice"]:
        facts["repeat_initiative"] = action == "repeat_initiative"
        state["phase"] = "done"
        return {"kind": "outside_decision", "line": "Я сам попрошу уточнить это правило."
                if facts["repeat_initiative"] else "В этот раз я не буду обращаться.",
                "causes": (refs["W4"],), "outcome": {"initiative": facts["repeat_initiative"], "unprompted": True}}
    raise AssertionError(action)
