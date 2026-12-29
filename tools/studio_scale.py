"""Bounded, resumable 10E worker. Default operation only audits local archives."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import shutil
import signal
import sqlite3
import time

from psyforge.studio import actors, jobs, replay, studies
from psyforge.studio.__main__ import models
from psyforge.studio.scale_status import BLOCKS, DIGEST, plan

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "runs/studio/scale10"
ENGINE = json.loads((ROOT / "docs/studio/v7/scale-engine.json").read_text())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stopped(e):
    return e["session"]["outcome"].startswith("Остановка")


def verify(root, key, params):
    seed = params["seed"]
    with closing(studies.open_study(root/"series", key)) as db:
        m = studies.manifest(db)
        require(m["id"] == key and m["model"] == actors.DEFAULT and m["model_digest"] == DIGEST
                and m["sources"] == ENGINE and m["version"] == 8, "Другая серия или модель")
        require(m["params"] == dict(params, local="agents", model=actors.DEFAULT), "Параметры")
        require(studies.integrity(db)["same_code"], "Изменён движок")
        require([(p, s) for p, s, _ in m["indices"]] ==
                [("training", seed), ("validation", seed+1), ("neutral", seed+1)], "Старты")
        counts = dict(lives=0, meetings=0, stops=0, neutral_lives=0, neutral_meetings=0, neutral_stops=0)
        validation = []
        for part, start, _ in m["indices"]:
            run = json.loads(studies.recording(db, part, start))
            prefix = "neutral_" if part == "neutral" else ""
            require(run["seed"] == start and run["transfer"] == (part != "neutral"), "Перенос")
            for method, branch in enumerate(run["branches"]):
                if part == "validation":
                    followup = [e for e in branch["episodes"] if e["phase"] == "после"]
                    require(len(followup) == 6, "Период наблюдения")
                    validation.append(studies.metrics(followup)["demands"])
                counts[prefix+"lives"] += 1
                for day, e in enumerate(branch["episodes"]):
                    frames = e["frames"]
                    require(bool(frames) == (method < 7 and 2 <= day < 38), "Расписание")
                    if frames:
                        counts[prefix+"meetings"] += 1
                        counts[prefix+"stops"] += int(stopped(e))
        require(counts["meetings"] + counts["neutral_meetings"] == m["totals"]["meetings"], "Встречи")
        require(replay.reproduce(db)["generated"] == 0, "Повтор")
        return counts, validation


def inspect(root):
    tasks = {}
    for path in sorted((root/"jobs").glob("*.json")):
        t = json.loads(path.read_bytes())
        i = (t["params"]["seed"] - 92600)//2
        require(i in range(BLOCKS) and i not in tasks and t["params"] == plan(i)
                and t["series"] and t["sources"] == ENGINE and t["digest"] == DIGEST
                and t["model"] == actors.DEFAULT and t["id"] == path.stem, "Несовместимая очередь")
        tasks[i] = t
    require(sorted(tasks) == list(range(len(tasks))), "Пропуск блока")
    total = dict(blocks=0, lives=0, meetings=0, stops=0, neutral_lives=0, neutral_meetings=0,
                 neutral_stops=0, saved_answers=0, seconds=0)
    measurements = []
    for i in range(len(tasks)):
        t = tasks[i]
        path = root/"jobs"/(t["id"]+".sqlite")
        if path.exists():
            with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
                total["saved_answers"] += db.execute("SELECT count(*) FROM choices").fetchone()[0]
        total["seconds"] += t["seconds"] if "seconds" in t else 0
        if t["state"] != "done":
            require(i == len(tasks)-1, "Пропуск незавершённого блока")
            total["checkpoint"] = {k:t.get(k) for k in ("id","state","part","seed","method","day","reused","error")}
            break
        counts, validation = verify(root, t["id"], plan(i))
        measurements.append(validation)
        for name, value in counts.items():
            total[name] += value
        total["blocks"] += 1
    total["non_stopped"] = total["meetings"] - total["stops"]
    if measurements:
        total["validation_demands_delta_per_100"] = {
            method:studies.interval([(row[i]-row[-1])*100/6 for row in measurements])
            for i, method in enumerate(studies.METHODS[:-1])}
    total["complete"] = total["blocks"] == BLOCKS and total["lives"] >= 500 and total["meetings"] >= 15000
    return total


def work(root, seconds, stop):
    import fcntl
    root.mkdir(parents=True, exist_ok=True)
    with (root/"worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        q = jobs.Queue(root, models)
        require(q.loaded == ENGINE and models().get(actors.DEFAULT) == DIGEST, "Проверьте движок и Qwen")
        end = time.monotonic()+seconds
        report = inspect(root)
        reason = None
        def halt():
            nonlocal reason
            if not reason:
                incoming = stop()
                if incoming:
                    reason = incoming if isinstance(incoming, str) else "signal"
                elif (root/"PAUSE").exists():
                    reason = "PAUSE"
                elif time.monotonic() >= end:
                    reason = "duration"
                elif shutil.disk_usage(root).free < 3*1024**3:
                    reason = "disk"
                if reason:
                    jobs.persist(root/"last-stop.json", dict(reason=reason, at=jobs.now()))
            return bool(reason)
        for i in range(report["blocks"], BLOCKS):
            if halt():
                break
            require(models().get(actors.DEFAULT) == DIGEST, "Другая модель")
            if "checkpoint" in report:
                task = q.control(report.pop("checkpoint")["id"], "resume")
            else:
                task = q.start(plan(i), True)
            print(json.dumps(dict(block=i+1, id=task["id"]), ensure_ascii=False), flush=True)
            while q.thread.is_alive():
                q.thread.join(1)
                if halt():
                    with q.lock:
                        if q.active:
                            q.control(q.active, "pause")
                    q.thread.join()
                    break
            state = q.get(task["id"])
            require(state["state"] in ("done","paused"), state.get("error"))
            if state["state"] == "paused":
                break
            verify(root, task["id"], plan(i))
            if halt():
                break
        final = inspect(root)
        if reason:
            final["stop_reason"] = reason
        return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=0)
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error("Нужна неотрицательная длительность")
    stopped = []
    if args.seconds:
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda number, _: stopped.append(signal.Signals(number).name))
    status = work(HOME, args.seconds, lambda: stopped[0] if stopped else None) if args.seconds else inspect(HOME)
    print(json.dumps(status, ensure_ascii=False, indent=2))
