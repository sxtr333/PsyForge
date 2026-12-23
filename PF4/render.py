"""Создать автономную панель и записи для Godot. Использует только данные PF4-v1."""
import argparse, json, math
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def scene(ex):
    result={"roles":["Собеседник","Роман","Ведущий"],"branches":{"A":[],"B":[]},"seed":ex["seed"]}
    for d in ex["days"]:
        for side,frames in result["branches"].items():
            decision=d[side]
            x,z,yaw,mood={"pause":(-.15,.85,-67,"ожидание"),"ask":(-.73,.26,-65,"интерес"),
                         "plan":(-.50,-.43,-82,"спокойствие"),"skip":(.45,1.05,22,"напряжение")}[decision["action"]]
            week=d["week"]
            start=[[-2.58,-.8,64,"интерес"],[0,.43,-60,"ожидание"],[2.48,-1.2,-52,"спокойствие"]]
            end=[[-2.33,-.60,72,"ожидание"],[x,z,yaw,mood],[2.5,-1.35,-52,"спокойствие"]]
            for i,(actor,line,poses) in enumerate([("Собеседник",d["event"],start),("Роман",decision["line"],end)]):
                frames.append(dict(speaker=actor,line=f'Неделя {week}   /   {line}',poses=poses,week=week,
                               action=decision["action"] if i else None))
    return result

def render(path):
    s=read(path/"summary.json")
    records=[scene(ex) for ex in s["examples"]]
    data=dict(summary=s,subject=read(ROOT/"case/entry.json"),avatar=read(ROOT/"case/avatar.json"),
              obs=read(ROOT/"research/observed.json"),records=records)
    string=json.dumps(data,ensure_ascii=False,allow_nan=False).replace("<","\\u003c")
    html=(ROOT/"lab.html.in").read_text(encoding="utf-8").replace("__DATA__",string)
    for r in records:
        with (path/f'scene-{r["seed"]}.json').open('x',encoding='utf-8') as f:
            json.dump(r,f,ensure_ascii=False,indent=2)
    with (path/"PsyForge_Lab.html").open('x',encoding='utf-8') as f:
        f.write(html)

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("run",type=Path)
    render(cli.parse_args().run)

