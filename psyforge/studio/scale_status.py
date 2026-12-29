"""Read-only progress for the long 14B experiment. Never return model content."""
from contextlib import closing
import json
import re
import sqlite3

from .actors import DEFAULT
from .protocols import METHODS

DIGEST = "7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6"
BLOCKS = 32


def plan(i):
    return dict(seed=92600+2*i, repeats=1, count=44, variant=0, baseline=2, followup=6,
                cadence=1, order="125", window="после", endpoint="demands")


PARTS = ("training", "validation", "neutral")
VISITS = 36
PER_START = VISITS * 7


def locked(root):
    """Read the kernel lock, not the presence or timestamp of the file."""
    try:
        import fcntl
        with (root/"worker.lock").open("rb") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
    except (FileNotFoundError, ImportError):
        pass
    return False


def position(t):
    phase = PARTS.index(t.get("part", "training"))
    done = t.get("done", 0)
    if t["state"] == "done" or done == phase+1:
        return (3 if t["state"] == "done" else done)*PER_START, None
    if done != phase:
        raise ValueError("phase")
    if "method" not in t:
        return phase*PER_START, None
    method, day = t["method"], t["day"]
    if type(method) is not int or not 0 <= method < 8 or type(day) is not int or not 0 <= day < 44:
        raise ValueError("cursor")
    visits = min(max(day-2, 0), VISITS) if method < 7 else 0
    return (phase*PER_START + method*VISITS + visits,
            dict(branch=METHODS[method], episode=day+1, part=PARTS[phase]))


def summary(root):
    paths = list((root/"jobs").glob("*.json"))
    if not paths:
        return {}
    if len(paths) > BLOCKS:
        raise ValueError("blocks")
    tasks = [
        (json.loads(p.read_bytes()), p) for p in paths]
    tasks.sort(key=lambda row:row[0]["params"]["seed"])
    seconds = answers = main = neutral = finished = 0
    for i, (t, path) in enumerate(tasks):
        if (not re.fullmatch("[0-9a-f]{32}", path.stem) or t["id"] != path.stem or
                t["params"] != plan(i) or t["model"] != DEFAULT or t["digest"] != DIGEST or
                t["series"] is not True or t["state"] not in ("running","paused","pausing","error","done")
                or (i < len(tasks)-1 and t["state"] != "done")):
            raise ValueError("task")
        duration = t.get("seconds", 0)
        if type(duration) is not int or duration < 0:
            raise ValueError("duration")
        seconds += duration
        if t["state"] == "done":
            if not (root/"series"/(path.stem+".sqlite")).is_file():
                raise ValueError("series")
            finished += 1
            n = t["generated"]
            if type(n) is not int or n < 1:
                raise ValueError("answers")
            answers += n
        else:
            dbpath = path.with_suffix(".sqlite")
            with closing(sqlite3.connect(dbpath.resolve().as_uri()+"?mode=ro", uri=True, timeout=.15)) as db:
                answers += db.execute("SELECT count(*) FROM choices").fetchone()[0]
        offset, cursor = position(t)
        main += min(offset, 2*PER_START)
        neutral += max(0, offset-2*PER_START)
    state = t["state"]
    active = locked(root)
    if state == "done" and finished < BLOCKS:
        state = "between" if active else "paused"
    elif state in ("running", "pausing"):
        if not active:
            state = "interrupted"
        elif (root/"PAUSE").exists():
            state = "pausing"
    return dict(state=state, active=active, block=len(tasks), blocks=BLOCKS, finished=finished,
                cursor=cursor, seconds=seconds, answers=answers, main=main, neutral=neutral,
                mainTarget=2*PER_START*BLOCKS, neutralTarget=PER_START*BLOCKS)


def snapshot(root):
    try:
        return summary(root)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, OverflowError):
        return dict(state="unavailable")
