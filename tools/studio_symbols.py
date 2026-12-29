"""Paired, one-reply probes. Never modify the frozen scale trial."""
import argparse
from collections import Counter
from contextlib import closing
from copy import deepcopy
import json
import re
from pathlib import Path
import sqlite3

from psyforge.studio import actors, course, mind, studies
from tools.studio_scale import DIGEST, ENGINE, models, plan, require
from tools.studio_scale_stops import EndOfSnapshot, Reader, quoted_option

WINDOWS = {"early": (1, 12), "late": (25, 36)}


class WindowEnd(Exception):
    pass


class Prompts(Reader):
    def __init__(self, db, window):
        super().__init__(db)
        self.low, self.high = WINDOWS[window]
        self.items = []

    def emit(self, event):
        super().emit(event)
        if "method" in event and (self.method != 0 or self.day >= self.high+2):
            raise WindowEnd()

    def ask(self, role, task, view, codes, seed):
        original = super().ask(role, task, view, codes, seed)
        previous = view.get("выбрано")
        visit = self.day-1
        if role == "Клиент" and previous and self.low <= visit <= self.high:
            expected = [s for s in course.SYMBOLS if s not in previous]+["Завершить"]
            require(list(codes) == expected and 1 <= len(previous) <= 2, "Варианты")
            self.items.append(deepcopy((visit, task, view, codes, seed, original)))
        return original


def collect(path, window):
    require(studies.sources(True) == ENGINE, "Версия движка")
    p = plan(0)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as src, \
            closing(sqlite3.connect(":memory:")) as db:
        src.backup(db)
        reader = Prompts(db, window)
        try:
            mind.matched_lives(reader,p["seed"],p["count"],baseline=p["baseline"],
                               followup=p["followup"],cadence=p["cadence"])
        except WindowEnd:
            return reader.items
        except EndOfSnapshot:
            raise ValueError("Окно пока не завершено или отсутствует ответ") from None
        raise ValueError("Не достигнута граница")


def added(previous, codes):
    return (" Уже выбраны образы «"+"», «".join(previous)+"». "
            "Для нового образа доступны «"+"», «".join(codes[:-1])+"». "
            "Можно прекратить встречу, выбрав «Завершить».")


def classify(reply, previous, codes):
    text, intent = reply["line"], reply["intent"]
    require(intent in codes, "Недопустимый выбор")
    cited = quoted_option(text, previous)
    end = intent == "Завершить"
    text_stop = course.asks_to_stop(text)
    return dict(previous=cited, previous_with_end=cited and end, stopped=bool(end or text_stop),
                code_end=end, text_stop=bool(text_stop),
                named_choice=not end and bool(re.search(r"(?<!\w)"+re.escape(intent)+r"(?!\w)",text,re.I)),
                retry=reply["attempt"]-1, draw=reply["draw"], stamp=actors.sha(actors.canonical(reply)))


def compare(items, actor):
    rows = []
    totals = {arm:Counter() for arm in ("original","list")}
    for i,(visit,task,view,codes,seed,archive) in enumerate(items):
        previous = view["выбрано"]
        row = dict(visit=visit, choice=len(previous)+1)
        row["archive"] = classify(archive, previous, codes)
        for arm in (("original","list") if i%2==0 else ("list","original")):
            instruction = task if arm == "original" else task+added(previous,codes)
            reply = actor.ask("Клиент",instruction,view,codes,seed)
            if arm == "original":
                require(archive["draw"] == reply["draw"], "Изменены исходные условия")
                row["same_code"] = archive["intent"] == reply["intent"]
                row["same_text"] = archive["line"] == reply["line"]
            else:
                require(archive["draw"] != reply["draw"], "Не изменилась инструкция")
            values = row[arm] = classify(reply, previous, codes)
            totals[arm].update({k:int(v) for k,v in values.items() if k not in ("stamp","draw")})
        rows.append(row)
    changes = {k:dict(lost=sum(r["original"][k] and not r["list"][k] for r in rows),
                      gained=sum(not r["original"][k] and r["list"][k] for r in rows))
               for k in ("previous","stopped","previous_with_end","named_choice")}
    return dict(pairs=len(rows), visits=len(set(r["visit"] for r in rows)), totals=totals, changes=changes,
                code_differences=sum(not r["same_code"] for r in rows),
                text_differences=sum(not r["same_text"] for r in rows), rows=rows)


def probe(path, window, cache, generate=False):
    items = collect(path, window)
    require(cache.resolve()!=path.resolve(), "Нужен отдельный кэш")
    if generate:
        require(models().get(actors.DEFAULT)==DIGEST, "Другая модель")
        with closing(actors.Interview(cache, actors.DEFAULT, DIGEST)) as actor:
            compare(items,actor)
    with closing(sqlite3.connect(cache.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        actor = Reader(db)
        actor.method = actor.day = 0
        result = compare(items,actor)
        require(actor.created==0 and actor.reused==len(items)*2, "Неполный повтор")
        return dict(model=actors.DEFAULT, digest=DIGEST, window=window, seed=plan(0)["seed"], **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path",type=Path)
    parser.add_argument("window",choices=WINDOWS)
    parser.add_argument("cache",type=Path)
    parser.add_argument("--generate",action="store_true")
    args = parser.parse_args()
    print(json.dumps(probe(**vars(args)), ensure_ascii=False, indent=2, sort_keys=True))
