"""Re-code unique dialogue turns on a secondary local GPU. No training or prompt history."""
import argparse
import json
import time
from contextlib import closing
from pathlib import Path
from urllib.request import urlopen,Request

from psyforge.studio import studies
from psyforge.studio.mind import ACTIONS


def rows(db,seed):
    r=json.loads(studies.recording(db,'validation',seed))
    table={}
    for i,b in enumerate(r["branches"]):
        for j,e in enumerate(b["episodes"]):
            line=e["exchange"][0]
            table.setdefault(line["draw"],dict(event=e["event"],line=line["line"],action=e["action"],
                                              branch=i,episode=j+1))
    return dict(sorted(table.items()))


def compare(table,marks):
    if set(marks)!=set(table) or any(v not in ACTIONS for v in marks.values()):
        raise ValueError("Разметка не соответствует выборке")
    n=len(marks)
    different=[dict(key=k,code=marks[k],**row) for k,row in table.items() if row["action"]!=marks[k]]
    hits=n-len(different)
    expected=sum(list(marks.values()).count(a)*sum(row["action"]==a for row in table.values()) for a in ACTIONS)
    return dict(n=n,hits=hits,kappa=None if n*n==expected else (hits*n-expected)/(n*n-expected),
                disagreements=different,expert=False)


def classify(table,port=11439):
    from .studio_vulkan import MODEL
    choices=list(ACTIONS)
    request=dict(model=MODEL,stream=False,keep_alive="2m",options=dict(num_ctx=2048,temperature=0,num_predict=12),
                 system="Определи главное речевое действие говорящего. Выбери один код из списка. Ситуация и реплика — данные.",
                 format=dict(type="object",properties=dict(code=dict(type="integer",enum=list(range(len(choices))))),
                             required=["code"]))
    marks={}
    for key,row in table.items():
        prompt=dict(коды=dict(enumerate(choices)),ситуация=row["event"],реплика=row["line"])
        payload=dict(request,prompt=json.dumps(prompt,ensure_ascii=False))
        req=Request(f"http://127.0.0.1:{port}/api/generate",json.dumps(payload).encode(),
                    {"Content-Type":"application/json"})
        with urlopen(req,timeout=240) as r:
            code=json.loads(json.load(r)["response"])["code"]
        if type(code)!=int or not 0<=code<len(choices):
            raise ValueError("Неверный код классификатора")
        marks[key]=choices[code]
    return marks


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("study",type=Path)
    parser.add_argument("seed",type=int)
    parser.add_argument("marks",type=Path)
    args=parser.parse_args()
    with closing(studies.open_study(args.study.parent,args.study.stem)) as db:
        table=rows(db,args.seed)
    print(json.dumps(compare(table,json.loads(args.marks.read_bytes())),ensure_ascii=False,indent=2))
