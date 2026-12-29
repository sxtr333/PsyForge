"""Experimental private association and order checks, isolated from Studio v8."""
import re

from . import actors, course

STOP = "Завершить"
SKIP = "Не выбирать"
FREE = "Назвать ассоциацию"
FIRST = ("Ты Энди. Какой ещё образ сейчас возникает у тебя в связи с разговором? "
         "Назови его своими словами без списка. Можешь отказаться от выбора или завершить встречу.")
OPTIONAL = (" Если не хочешь выбирать образ, скажи об этом и укажи код «Не выбирать». "
            "Если хочешь закончить встречу, выбери «Завершить».")
LINK = (" Сопоставь свою первую ассоциацию с доступными образами. "
        "Если ничего не подходит, можешь не выбирать.")
REFUSAL = re.compile(r"\b(?:не (?:готов\w*|хочу|буду|могу|стану|желаю) (?:сейчас |пока )?(?:выб\w*|назыв\w*|назвать|продолжа\w*)|"
                     r"не выбираю|отказываюсь|ничего не подходит|ни один (?:из них |образ )?не подходит|"
                     r"затрудняюсь (?:с выбором|выбрать)|не знаю,? что выбрать)\b",re.I)


def flags(reply, options):
    intent, line = reply["intent"], reply["line"]
    if intent not in options:
        raise ValueError("Недопустимое решение")
    stopped = intent == STOP or course.asks_to_stop(line)
    refused = intent == SKIP or bool(REFUSAL.search(line))
    named = intent in course.SYMBOLS and bool(re.search(
        r"(?<!\w)"+re.escape(intent)+r"(?!\w)",line,re.I))
    explicit = named and bool(re.search(
        r"(?:^|[.!?]\s+)(?:я )?(?:выбираю|выбрал|беру|выберу) (?:образ )?[«“'\" ]*"+
        re.escape(intent)+r"(?!\w)",line,re.I))
    return dict(intent=intent, stop=bool(stopped), refusal=refused, named=named, explicit=explicit,
                draw=reply["draw"], stamp=actors.sha(actors.canonical(reply)), retries=reply["attempt"]-1)


def decide(first, replies):
    signals = ([first] if first else [])+list(replies.values())
    if any(s["stop"] for s in signals):
        return "stop"
    if any(s["refusal"] for s in signals):
        return "refusal"
    if set(replies) != {"forward","reverse"}:
        raise ValueError("Неполная пара")
    a,b = replies["forward"], replies["reverse"]
    if a["intent"] != b["intent"]:
        return "different"
    if not (a["named"] and b["named"]):
        return "unnamed"
    return "match"


def probe(actor, item, association, backwards_first):
    _, task, view, codes, seed, _ = item
    available = codes[:-1]
    previous = view["выбрано"]
    if list(available) != [s for s in course.SYMBOLS if s not in previous] or codes[-1]!=STOP:
        raise ValueError("Порядок кодов или доступные образы изменились")
    first, answers = None, {}
    if association:
        intentions = [FREE, SKIP, STOP]
        thought = actor.ask("Клиент",FIRST+OPTIONAL,view,intentions,seed+690001)
        first = flags(thought,intentions)
        if first["stop"] or first["refusal"]:
            return dict(first=first,answers={},decision=decide(first,{}))
        view = dict(view,первая_ассоциация=thought["line"])
        task += LINK
    options = [*available,SKIP,STOP]
    for reverse in (backwards_first,not backwards_first):
        labels = available[::-1] if reverse else available
        menu = (" Уже выбраны образы «"+"», «".join(previous)+"». "
                "Для нового образа доступны «"+"», «".join(labels)+"».")
        reply = actor.ask("Клиент",task+menu+OPTIONAL,view,options,seed)
        answers["reverse" if reverse else "forward"] = flags(reply,options)
    return dict(first=first,answers=answers,decision=decide(first,answers))
