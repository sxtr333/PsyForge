"""Read-only process audit of Studio 7 longitudinal courses. No model requests."""
import argparse
import json
import math
from collections import Counter
from contextlib import closing
from itertools import combinations
from pathlib import Path
from . import course, studies, plan_check


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_field(frames, session):
    placed=[f for f in frames if "figures" in f]
    if not session["cast"]:
        require(not placed and session["field"] is None,"Поле без выбора образов")
        return
    cast=session["cast"]
    require(len(set(cast))==len(cast)==3 and set(cast)<=set(course.SYMBOLS),"Неверные образы")
    expected=course.stage(cast,course.LAYOUTS.index(session["layout"]))
    require(placed and expected==placed[0]["figures"],"Начальные позиции не соответствуют выбору")
    previous=expected
    for f in placed[1:]:
        figures=f["figures"]
        who=f["role"]
        require(set(figures)==set(cast) and who in cast,"Изменение состава")
        require(previous[who]==f["fromPos"],"Разрыв положения")
        require(all(figures[k]==previous[k] for k in cast if k!=who),"Сдвиг другой фигуры")
        require(all(v["look"] in cast and v["look"]!=k and -.2<=v["x"]<=2.3 and 0<=v["z"]<=2.1
                    for k,v in figures.items()),"Невозможный взгляд или положение")
        require(all(math.hypot(a["x"]-b["x"],a["z"]-b["z"])>=.70
                    for a,b in combinations(figures.values(),2)),"Пересечение фигур")
        previous=figures
    # SQLite JSON is sorted by key. Restore cast order before computing ordered pairs.
    ordered=[dict(f,figures={k:f["figures"][k] for k in cast}) for f in placed]
    require(studies.raw(course.field_reading(ordered))==studies.raw(session["field"]),"Сводка движения не совпадает с кадрами")
    require(len(ordered) in (4,7,10),"Неполный раунд")
    if "assessment" in session:
        from .empathy import aliases,waves
        list(waves(frames,verify=True))
        cast=list(aliases(expected))
    for start in range(1,len(ordered),3):
        group=ordered[start:start+3]
        require([f["role"] for f in group]==cast,"Очередь движения нарушена")
        require(sum(f["action"]=="Сдвинуть метку" for f in group)<=1,"Два сдвига метки в раунде")


def check_course(episodes):
    encounters=Counter()
    last=None
    for day,e in enumerate(episodes):
        s=e["session"]
        frames=e["frames"]
        if not frames:
            continue
        tech=s["tech"]
        encounters[tech]+=1
        require(s["course"]["number"]==encounters[tech],"Неверный номер встречи")
        questions=[f for f in frames if f.get("objective")]
        phases=course.GUIDES[tech]["stages"]
        require(questions and [f["phase"] for f in questions]==phases[:len(questions)],"Порядок фаз нарушен")
        require(s["outcome"].startswith("Остановка") or len(questions)==5,"Необъяснимое прерывание")
        if s["outcome"].startswith("Остановка"):
            require(not s["skill"] and (frames[-1].get("stop_reason") or frames[-1]["intent"]=="Завершить"),
                    "Неподтверждённая остановка")
        require(bool(s["skill"])==(s["outcome"]=="План"),"План без основания")
        if tech==0:
            check_field(frames,s)
        require(s["previous_visit"]==last,"Разрыв курса")
        trial=s["course"]["trial"]
        samples=[] if last is None else [dict(day=i,**episodes[i]) for i in range(max(last,day-8),day)]
        prior=episodes[last]["session"] if last is not None else None
        require(trial==course.trial_record(prior,samples),"Проба не соответствует прошлому опыту")
        last=day
        yield day,e,len(questions)


def ending(event):
    """Explain v7 decisions from stored codes without changing scores."""
    s=event["session"]
    frame=event["frames"][-1]
    if s["outcome"]=="Остановка ведущим":
        return "ведущий"
    if frame.get("stop_reason"):
        return "остановка · "+frame["stop_reason"]
    if s["outcome"]=="Сомнение":
        require(frame["intent"]=="Сомнение","Неверный код сомнения")
        return "код сомнения"
    if "assessment" in s:
        expected=plan_check.assess(s["tech"],frame["line"])
        require(s["assessment"]==expected and (expected["reason"]=="план")==(s["outcome"]=="План"),
                "Неверное основание переноса")
        return expected["reason"]
    import re
    negative=re.search(r"\bне (?:хочу|буду|могу|готов|планирую|стану)\b",frame["line"].lower())
    detected=not negative and course.plan_evidence(s["tech"],frame["line"])
    require(detected==(s["outcome"]=="План"),"Правило плана не совпало с записью")
    return "отрицание" if negative else "план" if detected else "нет маркеров"


def audit(path):
    path=Path(path)
    output=[]
    with closing(studies.open_study(path.parent,path.stem)) as db:
        m=studies.manifest(db)
        require(m["version"] in (7,8) and m["model"],"Нужна серия с ИИ версии 7 или 8")
        integrity=studies.integrity(db)
        for part,seed,_ in m["indices"]:
            run=json.loads(studies.recording(db,part,seed))
            require(run["model_digest"]==m["model_digest"],"Разные модели")
            for branch,b in enumerate(run["branches"]):
                for day,e,n in check_course(b["episodes"]):
                    s=e["session"]
                    field=s.get("field")
                    after=b["episodes"][day+1:]
                    output.append(dict(part=part,seed=seed,branch=branch,day=day,
                        technique=s["tech"],visit=s["course"]["number"],path=s["course"]["path"],stages=n,
                        ending=ending(e),disputed=plan_check.disputed(e),last_frame=len(e["frames"]),outcome=s["outcome"],first_action=e["action"],first_control=run["branches"][7]["episodes"][day]["action"],
                        followup=[f["action"] for f in after if f["phase"]=="после"],
                        cast=s.get("cast"),movements=len(field["actions"]) if field else 0,
                        blocked=field["blocked"] if field else 0))
    require(len(output)==m["totals"]["meetings"],"Потеряны встречи")
    summary={}
    for i,name in enumerate(course.METHODS[:6]):
        own=[r for r in output if r["branch"]==i and r["part"]=="validation"]
        summary[name]=dict(meetings=len(own),followups=sum(r["visit"]>1 for r in own),
            full_sequences=sum(r["stages"]==5 and not r["outcome"].startswith("Остановка") for r in own),
            endings=dict(Counter(r["ending"] for r in own)),
            outcomes=dict(Counter(r["outcome"] for r in own)),paths=dict(Counter(r["path"] for r in own)),
            disputed=sum(r["disputed"] for r in own),placements=sum(bool(r["cast"]) for r in own),
            first_actions=dict(Counter(r["first_action"] for r in own)),
            different_from_control=sum(r["first_action"]!=r["first_control"] for r in own))
    return dict(study=m["id"],model=m["model"],digest=m["model_digest"],verified=integrity,
                validation_direct_only=summary,all_partitions=output)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database",type=Path)
    print(json.dumps(audit(parser.parse_args().database),indent=2,ensure_ascii=False))
