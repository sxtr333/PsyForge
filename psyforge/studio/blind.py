"""Two-step, local evaluation of previously coded events for the P-01 profile."""
import json
from contextlib import closing, nullcontext
from .actors import Interview, VERSION as AI_VERSION
from .mind import ACTIONS, matched_lives
import re
from collections import Counter
from statistics import mean

from .life import ANCHORS, PEOPLE
from .model import OPTIONS, VERSION, trajectory
from .studies import digest, raw, sources

EXAMPLE = [
    dict(id="sample-01",person="Коллега",event="Коллега предлагает проверить две разные записи о смене.",anchor="D05"),
    dict(id="sample-02",person="Мать",event="Мать говорит, что сегодня у неё нет времени на разговор.",anchor="D02")
]
LABELS = [{"id":"sample-01","action":"Уточнить"},{"id":"sample-02","action":"Уйти"}]


def check_items(items):
    if not isinstance(items,list) or not 1<=len(items)<=100:
        raise ValueError("Нужно от 1 до 100 ситуаций")
    seen=set()
    for item in items:
        if not isinstance(item,dict) or set(item)!={"id","event","person","anchor"}:
            raise ValueError("Допустимы только id, event, person, anchor. Исходы передаются отдельно.")
        if not all(isinstance(s,str) for s in item.values()):
            raise ValueError("Поля должны быть строками")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", item["id"]) or item["id"] in seen:
            raise ValueError("Неверный или повторный id")
        seen.add(item["id"])
        if item["person"] not in PEOPLE or item["anchor"] not in ANCHORS:
            raise ValueError("Неизвестный собеседник или карточка")
        if not 3<=len(item["event"].strip())<=500 or any(x in item["event"] for x in "<>"):
            raise ValueError("Проверьте длину и формат описания")


def predict(items,seed=42,draws=20,variant=0,model=None,model_digest=None):
    """No label argument or access to the dossier's outcome records."""
    check_items(items)
    if type(draws)!=int or not 1<=draws<=50 or type(seed)!=int or not 0<=seed<=10**9:
        raise ValueError("Проверьте число повторов и начальное число")
    if type(variant)!=int or variant not in (-1,0,1):
        raise ValueError("Неизвестная реконструкция")
    if model and len(items)*draws>100:
        raise ValueError("Для Ollama выберите не более 100 пар ситуация × повтор")
    predictions=[]
    options=list(ACTIONS) if model else OPTIONS
    with (closing(Interview(":memory:",model,model_digest)) if model else nullcontext()) as actor:
        for item in sorted(items,key=lambda v:v["id"]):
            scenario=(item["event"],item["person"],"Можно уточнить, что произошло?",
                      "Я настаиваю на своём.","Поговорим об этом.",item["anchor"])
            counts=Counter()
            for i in range(draws):
                if actor:
                    stimulus=(item["event"],item["person"],item["anchor"])
                    choice=matched_lives(actor,seed+i,1,variant,events=[stimulus],probe=True)
                    counts[choice["intent"]]+=1
                else:
                    r=trajectory(seed+i,1,variant,situations=[scenario],probe=True)
                    counts[r["branches"][0]["episodes"][0]["action"]]+=1
            predictions.append(dict(id=item["id"],frequencies=[counts[o]/draws for o in options]))
    return dict(case="P-01",version=AI_VERSION if model else VERSION,inputs=digest(raw(items)),predictions=predictions,
                sources=sources(bool(model)),options=options,seed=seed,draws=draws,variant=variant,model=model,
                model_digest=model_digest,example=items==EXAMPLE)


def score(forecast,labels):
    options=forecast.get("options", OPTIONS)
    outcomes={}
    if not isinstance(labels,list):
        raise ValueError("Нужен список исходов")
    for row in labels:
        if (not isinstance(row,dict) or set(row)!={"id","action"} or not isinstance(row["id"],str)
                or row["id"] in outcomes or row["action"] not in options):
            raise ValueError("Проверьте уникальность id и коды действий")
        outcomes[row["id"]]=row["action"]
    if set(outcomes)!={p["id"] for p in forecast["predictions"]}:
        raise ValueError("Список исходов не совпадает с запечатанным набором")
    cases=[]
    for p in forecast["predictions"]:
        values=p["frequencies"]
        actual=outcomes[p["id"]]
        brier=sum((v-int(actual==a))**2 for a,v in zip(options,values))
        top=[a for a,v in zip(options,values) if v==max(values)]
        cases.append(dict(**p,actual=actual,top=top,brier=brier))
    return dict(cases=cases, brier=mean(c["brier"] for c in cases),uniform=1-1/len(options),
                unambiguous_hits=sum(c["top"]==[c["actual"]] for c in cases),
                ties=sum(len(c["top"])>1 for c in cases),example=forecast["example"])


def seal(root,forecast):
    root.mkdir(exist_ok=True,parents=True)
    data=raw(forecast)
    key=digest(data)
    path=root/(key+".json")
    if not path.exists():
        with path.open("xb") as file:
            file.write(data)
    return key


def reveal(root,key,labels):
    if not isinstance(key,str) or not re.fullmatch("[0-9a-f]{64}",key):
        raise ValueError("Проверьте идентификатор прогноза")
    data=(root/(key+".json")).read_bytes()
    if digest(data)!=key:
        raise ValueError("Файл прогноза изменён")
    result=score(json.loads(data),labels)
    target=root/(key+".result")
    if target.exists():
        if target.read_bytes()!=raw(result):
            raise ValueError("Исходы уже зафиксированы и отличаются")
    else:
        with target.open("xb") as file:
            file.write(raw(result))
    return result
