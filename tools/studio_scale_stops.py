"""Read-only diagnosis of the first training start. No new model calls."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from types import FunctionType

from psyforge.studio import actors, course, mind, replay, studies
from tools.studio_scale import DIGEST, ENGINE, plan, require


class EndOfSnapshot(Exception):
    pass


class Snapshot(replay.Lookup):
    def __init__(self, db):
        super().__init__(db)
        self.seen = set()

    def execute(self, query, params):
        if not self.db.execute("SELECT 1 FROM choices WHERE key=?", params).fetchone():
            raise EndOfSnapshot()
        self.seen.add(params[0])
        return super().execute(query, params)


def quoted_option(line, options):
    # Literal quoted mentions are review candidates, never evidence of consent.
    return any(re.search(r"""[‘'"«“„]\s*""" + re.escape(word) + r"""\s*['"»”’“]""",
                         line, re.I) for word in options if word in course.SYMBOLS)


class Reader(actors.Interview):
    def __init__(self, store):
        self.model, self.digest = actors.DEFAULT, DIGEST
        self.db = Snapshot(store)
        self.created = self.reused = 0
        self.ready = True
        self.options = {}

    def emit(self, event):
        if "method" in event:
            self.method, self.day = event["method"], event["day"]

    def ask(self, role, task, view, codes, seed):
        reply = super().ask(role, task, view, codes, seed)
        if role == "Клиент" and "выбрано" in view:
            self.options[reply["draw"]] = codes, tuple(view["выбрано"])
        return reply


def audit(path):
    require(studies.sources(True) == ENGINE, "Другая версия движка")
    params = plan(0)
    counts, flags = Counter(), []
    def trace(actor, *args, **kwargs):
        result = course.session(actor, *args, **kwargs)
        frames, _, session = result
        counts["meetings"] += 1
        if session["outcome"] == "Остановка ведущим":
            counts["facilitator"] += 1
        elif session["outcome"] == "Остановка":
            last = frames[-1]
            code = last["stop_reason"] == "код"
            counts["client_code" if code else "text_only"] += 1
            selection = actor.options.get(last["draw"])
            if selection:
                choices, previous = selection
                require(set(choices)-{"Завершить"} == set(course.SYMBOLS)-set(previous), "Набор образов")
                counts["at_symbol_selection"] += 1
                offered = quoted_option(last["line"], choices)
                repeated = quoted_option(last["line"], previous)
                if code and (offered or repeated):
                    flags.append(dict(method=actor.method, episode=actor.day+1, frame=len(frames),
                                      offered=offered, previously_selected=repeated))
        else:
            counts["not_stopped"] += 1
        return result

    fn = mind.matched_lives
    run = FunctionType(fn.__code__, dict(fn.__globals__, session=trace), fn.__name__, fn.__defaults__)
    run.__kwdefaults__ = fn.__kwdefaults__
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as src, \
            closing(sqlite3.connect(":memory:")) as db:
        src.backup(db)
        n = db.execute("SELECT count(*) FROM choices").fetchone()[0]
        actor = Reader(db)
        complete = False
        try:
            run(actor, params["seed"], params["count"], baseline=params["baseline"],
                followup=params["followup"], cadence=params["cadence"])
            complete = True
        except EndOfSnapshot:
            require(n == len(actor.db.seen), "Есть ответы после пропуска")
        require(actor.created == 0 and actor.reused > 0, "Нет проверяемых ответов")
        return dict(training_seed=params["seed"], training_complete=complete,
                    unique=len(actor.db.seen), replayed=actor.reused, generated=actor.created,
                    counts=dict(counts), quoted_option_with_stop_code=flags)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    print(json.dumps(audit(parser.parse_args().cache), ensure_ascii=False, indent=2))
