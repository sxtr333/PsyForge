"""Rebuild AI trajectories from stored role responses. Never contact an inference service."""
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from . import actors, studies, course

ANSWER_KEYS=("role","line","voice","feeling","code","intent","draw","attempt")


class Lookup:
    """Only permit a successful read. An absent key must not fall through to inference."""
    def __init__(self, db):
        self.db=db

    def execute(self, query, params):
        if not query.startswith("SELECT body,stamp FROM choices"):
            raise ValueError("Повтор разрешает только чтение ответов")
        row=self.db.execute(query,params).fetchone()
        if row is None:
            raise ValueError("Контекст, параметры модели или сохранённый ответ изменились")
        return Found(row)


class Found:
    def __init__(self, row):
        self.row=row

    def fetchone(self):
        return self.row


def collect(source, report, dest):
    for part,seed,_ in report["indices"]:
        run=json.loads(studies.recording(source,part,seed))
        if (run["model"],run["model_digest"])!=(report["model"],report["model_digest"]):
            raise ValueError("Разные модели в одной серии")
        for branch in run["branches"]:
            for event in branch["episodes"]:
                for frame in event["frames"]+event["exchange"]:
                    if frame.get("voice")!="Ollama":
                        continue
                    answer={k:frame[k] for k in ANSWER_KEYS}
                    if "empathy" in frame:
                        answer["role"]=frame["empathy"]["alias"]
                    data=actors.canonical(answer)
                    key=frame["draw"]
                    stamp=actors.sha(key+data)
                    previous=dest.execute("SELECT stamp FROM choices WHERE key=?",(key,)).fetchone()
                    if previous and previous[0]!=stamp:
                        raise ValueError("Разные ответы под одним ключом")
                    dest.execute("INSERT OR IGNORE INTO choices VALUES (?,?,?)",(key,data,stamp))
    n=dest.execute("SELECT count(*) FROM choices").fetchone()[0]
    if n!=report["unique_draws"]:
        raise ValueError("Число решений отличается от паспорта")


def reproduce(db):
    report=studies.manifest(db)
    if not report.get("model"):
        raise ValueError("Нужна серия с ИИ")
    actor=actors.Interview(":memory:",report["model"],report["model_digest"])
    actor.original_stops=report['version']==8 and report['sources']['course.py']==course.ORIGINAL_V8
    with closing(actor.db) as store, tempfile.TemporaryDirectory() as work:
        collect(db,report,store)
        actor.db=Lookup(store)
        actor.ready=True
        replay=studies.create(Path(work),report["params"],actor=actor,replay_version=report["version"],replay_manifest=report)
        for k in ("fingerprint","indices","model_digest","candidate","totals","estimates","contrasts",
                  "sample","phases","training","validation","pairs","casts","stops","strata","techniques"):
            if report[k]!=replay[k]:
                raise ValueError("Расхождение при восстановлении — "+k)
        if report["params"].get("order")=="discover":
            for k in ("discovery","directions"):
                if report[k]!=replay[k]:
                    raise ValueError("Расхождение при восстановлении — "+k)
        return dict(reproduced=True,model=report["model"],unique_draws=report["unique_draws"],
                    replays=actor.reused,generated=actor.created)
