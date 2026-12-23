"""Read-only with respect to the study. Export checked text playback and per-wave report."""
import json, argparse, tempfile, shutil
import clock6 as c
import pilot as p
from pathlib import Path
LABELS={**p.ACTIONS,"effect":"следствие по коду","situation":"ситуация","open":"встреча","close":"завершение","error":"сбой"}
def verify(folder):
    cfg=p.read(folder/"plan.json")
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/"rebuild"
        tmp.mkdir()
        for f in ("plan.json","watermark.json"): shutil.copyfile(folder/f,tmp/f)
        shutil.copytree(folder/"attempts",tmp/"attempts")
        def never(*args):raise AssertionError("offline")
        try:p.run(tmp,cfg["model_digest"],never,lambda:False,cfg["origin"],rebuild=True)
        except p.Halt as e:
            if str(e)!="TIME_OR_STOP":raise
        if {f.name for f in folder.glob("*-*.json")}!={f.name for f in tmp.glob("*-*.json")}:
            raise ValueError("Разный состав записей")
        for path in folder.glob("*-*.json"):
            q=p.read(path)
            if not (tmp/path.name).exists() or p.read(tmp/path.name)!=q:raise ValueError("replay "+path.name)
    return True
def gather(folder):
    cfg=p.read(folder/"plan.json")
    if cfg["protocol"]!=p.P:raise ValueError("version")
    branches=[]
    for f in sorted(folder.glob("*-*.json")):
        x=p.read(f)
        if x["sha"]!=p.digest({k:v for k,v in x.items() if k!="sha"}): raise ValueError(f.name)
        if x["origin"]!=cfg["origin"] or x["summary"]!=p.brief(x) or f.stem!=f'{x["seed"]}-{x["arm"]}': raise ValueError("identity")
        for r in x["events"]:
            if r["attempt"] is not None:
                a=p.read(folder/"attempts"/f'{r["attempt"]:04d}.json')
                body=json.loads(a["raw"]["message"]["content"])
                if a["status"]!="accepted" or r["line"]!=body["line"] or r["action"]!=body["action"] or a["actor"]!=r["actor"] or a["key"][:3]!=[x["seed"],x["arm"] if r["wave"] else "T0",r["wave"]]:
                    raise ValueError("mismatch")
        branches.append(x)
    return branches
def analyse(b):
    def val(r,t):
        w=r["summary"]["waves"][t]
        return w["count"] if w["known"]==2 else None
    d={(r["seed"],r["arm"]):r for r in b}
    contrasts=[]
    for i,j in [("S","D"),("K","D"),("S","K")]:
        rows=[]
        for seed in p.P["seeds"]:
            x=d.get((seed,i));y=d.get((seed,j))
            if not x or not y or val(x,4) is None or val(y,4) is None:continue
            if x["summary"]["waves"][0]!=y["summary"]["waves"][0]:raise ValueError("T0")
            rows.append(dict(seed=seed,pp=50*(val(x,4)-val(y,4)),left=val(x,4),right=val(y,4)))
        contrasts.append(dict(pair=i+"−"+j,n=len(rows),seeds=rows,pp=sum(r["pp"] for r in rows)/len(rows) if rows else None))
    return contrasts
def export(folder,dest):
    sessions=gather(folder)
    if not sessions:raise ValueError("Нет сохранённых ответов. Проверь журнал.")
    contrasts=analyse(sessions)
    origin=sessions[0]["origin"]
    dest.mkdir(exist_ok=True,parents=True)
    stats=dict(origin=origin,comparisons=contrasts,planned=len(p.P["seeds"]),spatial=[v["seed"] for v in sessions if v["summary"]["spatial"]])
    p.save(dest/"metrics.json",stats)
    report=["# PF6 · "+origin,"","Два действия на точку. Первое — уточнить противоречие, второе — принять явный отказ. Значения описывают коды ответа виртуальной модели. Качество текста не размечено. Память в T4 доступна.",""]
    for row in sessions:
        if row["arm"]=="T0": continue
        report.append(f'## {row["seed"]} · {p.P["methods"][row["arm"]]["name"]} · {row["state"]}')
        last=None
        for t,w in enumerate(row["summary"]["waves"]):
            refs=[str(e["id"]) for e in row["events"] if e["wave"]==t and e["actor"]=="outside"]
            if w["known"]<2:
                report.append(f'- T{t} · неполные данные, {w["known"]}/2 доступно. Вывод отложен.')
                continue
            a=w["actions"]
            changes=[] if last is None else [LABELS[last[k]]+" → "+LABELS[a[k]] for k in range(2) if a[k]!=last[k]]
            text="Исходная проверка" if last is None else ", ".join(changes) if changes else "Коды не изменились"
            report.append(f'- T{t} · {w["count"]}/2. {text}. События '+", ".join(refs)+".")
            last=a
        report.append("")
    report.append("## Сопоставимые пары T4")
    for x in contrasts: report.append(f'- {x["pair"]} · {x["n"]}/4 пар. '+("Данных нет." if x["pp"] is None else str(x["pp"])+" п.п."))
    report.append("\nПричина изменений не установлена. Сравнение зависит от формулировок и доступной истории. Количество повторов не равно числу людей.")
    data=dict(records=sessions,methods={k:v["name"] for k,v in p.P["methods"].items()},labels=LABELS,stats=stats)
    html=(c.KIT/"viewer.in").read_text().replace("__DATA__",p.dump(data).replace("<","\\u003c"))
    for name,value in (("summary.md","\n".join(report)),("index.html",html)):
        tmp=dest/(name+".tmp")
        tmp.write_text(value,encoding="utf-8")
        tmp.replace(dest/name)
    return stats
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--verify",action="store_true")
    args=cli.parse_args()
    c.secure()
    src=c.OUT/"study"
    if args.verify:
        with (src/"writer.lock").open("a") as f:
            p.fcntl.flock(f,p.fcntl.LOCK_EX|p.fcntl.LOCK_NB)
            verify(src)
            print("OFFLINE REPLAY OK")
            print(export(src,c.OUT/"reader"))
    else:print(export(src,c.OUT/"reader"))
    print(c.OUT/"reader/index.html")
