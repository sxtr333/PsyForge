"""Two commands so reference actions need not be present on the inference machine."""
import argparse
import json
from pathlib import Path
from statistics import mean

from psyforge.studio import blind, studies, actors
from psyforge.studio.__main__ import models

MODELS = ("qwen2.5:7b-instruct", actors.DEFAULT)
VARIANTS = (-1, 0, 1)


def saved_forecast(folder, expected):
    for path in sorted(folder.glob("*.json")):
        data=path.read_bytes()
        if path.stem!=studies.digest(data):
            continue
        record=json.loads(data)
        if "predictions" in record and all(record.get(k)==v for k,v in expected.items()):
            return record


def predict(items,folder,seed=42100,draws=3,*,resume=False):
    blind.check_items(items)
    stamps=models()
    if not all(stamps.get(m) for m in MODELS):
        raise ValueError("Для сравнения нужны обе локальные модели Qwen")
    entries=[]
    for model in MODELS:
        for variant in VARIANTS:
            expected=dict(case="P-01",version=actors.VERSION,seed=seed,draws=draws,variant=variant,
                          inputs=studies.digest(studies.raw(items)),model=model,
                          model_digest=stamps[model],sources=studies.sources(True))
            forecast=saved_forecast(folder,expected) if resume else None
            if forecast is None:
                forecast=blind.predict(items,seed,draws,variant,model,stamps[model])
            if models().get(model)!=stamps[model]:
                raise ValueError("Модель изменилась во время прогноза")
            entries.append(dict(key=blind.seal(folder,forecast),model=model,variant=variant))
            print(model,variant,entries[-1]["key"],flush=True)
    return blind.seal(folder,dict(case="P-01",unit="scenario",entries=entries,seed=seed,
                                  draws=draws,inputs=studies.digest(studies.raw(items))))


def compare(folder,key,labels):
    def read(stamp):
        if not isinstance(stamp,str) or len(stamp)!=64 or any(x not in "0123456789abcdef" for x in stamp):
            raise ValueError("Неверный ключ")
        data=(folder/(stamp+".json")).read_bytes()
        if studies.digest(data)!=stamp:
            raise ValueError("Подмена файла до раскрытия")
        return json.loads(data)
    panel=read(key)
    synthetic_demo = panel["inputs"]=="53a7caf3d170b405486a75ab18947f71cd753b018363a4341b3f5fc99839e043"
    entries=panel["entries"]
    if [(r["model"],r["variant"]) for r in entries]!=[(m,v) for m in MODELS for v in VARIANTS]:
        raise ValueError("Неполная панель прогнозов")
    for e in entries:
        f=read(e["key"])
        if any(f[k]!=e[k] for k in ("model","variant")) or any(f[k]!=panel[k] for k in ("inputs","draws","seed")):
            raise ValueError("Нарушена сопоставимость")
        blind.score(f,labels)
    result=[]
    for e in entries:
        score=blind.reveal(folder,e["key"],labels)
        diffs=[c["brier"]-score["uniform"] for c in score["cases"]]
        result.append(dict(**e,brier=mean(c["brier"] for c in score["cases"]),
                           uniform=score["uniform"],vs_uniform=studies.interval(diffs),
                           unique_hits=score["unambiguous_hits"],ties=score["ties"],
                           differences=diffs,example=score["example"] or synthetic_demo))
    # The second half repeats the exact same ordered stimuli with the primary model.
    for a,b in zip(result[:3],result[3:]):
        b["vs_7b"]=studies.interval([y-x for x,y in zip(a["differences"],b["differences"],strict=True)])
    return dict(panel=key,inputs=panel["inputs"],draws=panel["draws"],unit="scenario",
                external_validation=False,example=all(r["example"] for r in result),results=result)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    sub=parser.add_subparsers(dest="action",required=True)
    generate=sub.add_parser("predict")
    generate.add_argument("items",type=Path)
    generate.add_argument("--resume",action="store_true")
    generate.add_argument("--draws",type=int,default=3)
    evaluate=sub.add_parser("compare")
    evaluate.add_argument("key")
    evaluate.add_argument("labels",type=Path)
    args=parser.parse_args()
    if args.action=="predict":
        print(predict(json.loads(args.items.read_bytes()),args.folder,draws=args.draws,resume=args.resume))
    else:
        print(json.dumps(compare(args.folder,args.key,json.loads(args.labels.read_bytes())),
                         ensure_ascii=False,indent=2))
