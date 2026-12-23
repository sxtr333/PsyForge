"""Offline reference data for parallel implementation. No model calls."""
import json
import math
from pathlib import Path

from .contracts import Case, Decision, FIGURES, NAMES, ORDER, Pair, Pose, Public, Record, View

ROOT = Path(__file__).resolve().parent / "examples"


def make_reference():
    start = tuple(Pose(x=x, z=z, yaw=y, mood="ожидание") for x, z, y in
                  [(-2.2, -0.6, 65), (0.0, 0.6, 0), (2.2, -0.6, -65)])
    case = Case(case_id="fixture-quiet", seed=42, mother_busy="18:00",
                brother_busy="19:00", start=start)
    streams, frames = {}, {}
    for branch in ("A", "B"):
        yes = branch == "B"
        final = "20:00" if yes else "19:00"
        script = [
            ("say", None, "Хочу договориться о часе тишины для учёбы."),
            ("say", None, "Давайте обсудим планы на вечер."),
            ("ask", None, "Когда вы заняты?") if yes else ("offer", "18:00", "Может, в 18:00?"),
            ("disclose", "18:00", "В 18:00 я занята."),
            ("disclose", "19:00", "Я занят в 19:00.") if yes else ("pass", None, "Пока послушаю."),
            ("offer", final, f"Тогда в {final}?"),
            ("accept", final, f"В {final} мне подходит."),
            ("accept", final, "Мне тоже подходит.") if yes else ("reject", final, "В это время я занят."),
            ("say", None, "Услышал ответы обоих."),
            ("say", None, "Что вы хотите уточнить?"),
        ]
        records, track, poses = [], [], start
        for tick, (action, slot, line) in enumerate(script):
            actor = ORDER[tick]
            dx = {"mother": 0.2, "brother": -0.2}.get(actor, 0.0)
            yaw = {"mother": 60, "brother": -60, "self": -40 if tick == 2 else 40}.get(actor, 0)
            mood = {"reject": "напряжение", "accept": "радость", "ask": "интерес"}.get(action, "ожидание")
            d = Decision(action=action, slot=slot, line=line, mood=mood,
                         dx=dx, dz=0.0, yaw=yaw)
            if actor in FIGURES:
                i = FIGURES.index(actor)
                p = Pose(x=poses[i].x + dx, z=poses[i].z, yaw=yaw, mood=mood)
                poses = poses[:i] + (p,) + poses[i+1:]
            public = Public(tick=tick, actor=actor, action=action, slot=slot, line=line, poses=poses)
            records.append(Record(branch=branch, public=public, raw=d,
                                  source="intro" if tick < 2 else "mock"))
            track.append(dict(speaker=NAMES[actor], line=line,
                              poses=[[p.x, p.z, p.yaw, p.mood] for p in poses]))
        streams[branch] = tuple(records)
        frames[branch] = track
    pair = Pair(case=case, a=streams["A"], b=streams["B"])
    view = View(tick=3, actor="mother", own_busy=case.mother_busy,
                allowed=("disclose", "pass"), history=tuple(r.public for r in pair.b[:3]))
    session = dict(roles=[NAMES[k] for k in FIGURES], branches=frames)
    return {"pair.json": pair.model_dump(mode="json"), "session.json": session,
            "view.json": view.model_dump(mode="json"), "decision.json": pair.b[3].raw.model_dump(mode="json"),
            **{t.__name__ + ".schema.json": t.model_json_schema() for t in (Decision, View, Pair)}}


def verify():
    data = make_reference()
    for name, obj in data.items():
        actual = json.loads((ROOT / name).read_text(encoding="utf-8"))
        if not name.endswith(".schema.json"):
            assert actual == obj, name
        else:
            assert set(actual["properties"]) == set(obj["properties"]), name
    pair = Pair.model_validate_json((ROOT / "pair.json").read_bytes())
    for stream in [pair.a, pair.b]:
        assert tuple(r.public.actor for r in stream) == ORDER
        for row in stream:
            for i, p in enumerate(row.public.poses):
                assert all(math.hypot(p.x-q.x, p.z-q.z) >= 1 for q in row.public.poses[:i])
    assert [r.public for r in pair.a[:2]] == [r.public for r in pair.b[:2]]
    assert pair.a[7].public.action == "reject" and pair.b[7].public.action == "accept"
    assert "19:00" not in (ROOT / "view.json").read_text(encoding="utf-8")
    print("FIXTURE OK | 2 x 10 | scripted | A=0 B=1 | no network")


if __name__ == "__main__":
    verify()
