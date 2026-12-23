"""Local CaSiNo derived-data protocol. Never downloads data or calls inference."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import re
from statistics import mean

PROTOCOL = "casino-v1"
ARMS = ("profile", "context")
TRAITS = {"extraversion", "agreeableness", "conscientiousness",
          "emotional-stability", "openness-to-experiences"}
ITEMS = {"food", "water", "firewood"}


def digest(*values):
    return hashlib.sha256(json.dumps([PROTOCOL, *values], sort_keys=True,
                                     allow_nan=False).encode()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def fields(obj, keys):
    require(isinstance(obj, dict) and set(obj) == set(keys), "Неверные поля")


def token(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value),
            "Нужен непрозрачный идентификатор SHA-256")
    return value


def validate_person(person):
    fields(person, ("id", "big_five", "svo", "priorities", "self_need"))
    token(person["id"])
    fields(person["big_five"], TRAITS)
    require(all(type(v) in (float, int) and 1 <= v <= 7 for v in person["big_five"].values()),
            "Ожидаются пять шкал от 1 до 7")
    require(person["svo"] in ("prosocial", "proself"), "Неверная ориентация")
    items = person["priorities"]
    require(isinstance(items, list) and len(items) == 3 and
            all(isinstance(v, str) for v in items) and set(items) == ITEMS, "Неверный порядок")
    labels = person["self_need"]
    require(isinstance(labels, list) and all(type(v) is bool for v in labels),
            "Допустимы только полные метки по каждой текстовой реплике")


def prepare(data):
    fields(data, ("release", "approved", "annotated", "synthetic", "dialogues"))
    require(data["approved"] is True and data["annotated"] is True and
            type(data["synthetic"]) is bool, "Нужны разрешение и проверка полноты")
    token(data["release"])
    rows = data["dialogues"]
    require(isinstance(rows, list) and rows, "Нет диалогов")
    ids, profiles, used, retained = set(), {}, set(), []
    skipped = Counter()
    for row in rows:
        fields(row, ("id", "speakers"))
        key = token(row["id"])
        require(key not in ids, "Дубликат диалога")
        ids.add(key)
        pair = row["speakers"]
        require(isinstance(pair, list) and len(pair) == 2, "Ожидается пара")
        for p in pair:
            validate_person(p)
            identity = (p["big_five"], p["svo"])
            require(profiles.setdefault(p["id"], identity) == identity, "Профили расходятся")
        require(pair[0]["id"] != pair[1]["id"], "Участник повторён в паре")
    for row in sorted(rows, key=lambda x: digest("keep", x["id"])):
        pair = row["speakers"]
        if any(not p["self_need"] for p in pair):
            skipped["no_text"] += 1
            continue
        people = {p["id"] for p in pair}
        if people & used:
            skipped["overlap"] += 1
            continue
        used.update(people)
        key = row["id"]
        target = min(pair, key=lambda p: digest("speaker", key, p["id"]))
        retained.append((digest("split", key), target))
    retained.sort(key=lambda t: t[0])
    cut = len(retained) * 7 // 10
    require(cut > 0, "Недостаточно независимых пар")
    positive = sum(any(p["self_need"][:3]) for _, p in retained[:cut])
    plans = {arm: [] for arm in ARMS}
    labels = {}
    for key, p in retained[cut:]:
        item = dict(id=key, priorities=p["priorities"])
        plans["context"].append(item)
        plans["profile"].append(dict(**item, big_five=p["big_five"], svo=p["svo"]))
        labels[key] = int(any(p["self_need"][:3]))
    review = dict(protocol=PROTOCOL, release=data["release"], synthetic=data["synthetic"],
                  total=len(rows), excluded=dict(skipped), train=cut, test=len(labels),
                  base=positive/cut, plans={k:digest(v) for k,v in plans.items()}, labels=labels)
    return plans, review


def predictions(plans, forecast):
    fields(plans, ARMS)
    for arm in ARMS:
        require(isinstance(plans[arm],list) and plans[arm], "Пустая выборка")
        for r in plans[arm]:
            fields(r, ("id","priorities","big_five","svo") if arm=="profile" else ("id","priorities"))
            token(r["id"])
    require(plans["context"] == [dict(id=r["id"],priorities=r["priorities"])
                                 for r in plans["profile"]], "Разные входные условия")
    fields(forecast, ("config", *ARMS))
    token(forecast["config"])
    for arm in ARMS:
        fields(forecast[arm], [r["id"] for r in plans[arm]])
        require(all(type(v) in (float,int) and 0 <= v <= 1
                    for v in forecast[arm].values()), "Неверная вероятность")
    return dict(plans={k:digest(v) for k,v in plans.items()}, forecast=forecast)


def paired(a, b):
    delta = [x-y for x,y in zip(a,b,strict=True)]
    rng = random.Random(73041)
    draws = sorted(sum(rng.choices(delta, k=len(delta)))/len(delta) for _ in range(5000))
    return dict(mean=mean(delta), interval=[draws[124],draws[4874]])


def evaluate(review, sealed):
    require(review["protocol"] == PROTOCOL and review["plans"] == sealed["plans"],
            "Неверное разбиение")
    forecast = sealed["forecast"]
    y = review["labels"]
    ids = sorted(y)
    require(len(ids)==review["test"] and ids and all(type(v) is int and v in (0,1)
                                                    for v in y.values()), "Повреждены исходы")
    fields(forecast, ("config", *ARMS))
    token(forecast["config"])
    losses = {"base": [(review["base"]-y[i])**2 for i in ids]}
    result = dict(n=len(ids), positive=sum(y.values()), base_brier=mean(losses["base"]),
                  synthetic=review["synthetic"], external_validation=False)
    for arm in ARMS:
        probs = forecast[arm]
        fields(probs, ids)
        require(all(type(v) in (float,int) and 0 <= v <= 1 for v in probs.values()),
                "Неверная вероятность")
        losses[arm] = [(probs[i]-y[i])**2 for i in ids]
        calibration = []
        for j in range(5):
            bucket = [i for i in ids if min(4, int(probs[i]*5))==j]
            if bucket:
                calibration.append(dict(bin=j,n=len(bucket),predicted=mean(probs[i] for i in bucket),
                                        observed=mean(y[i] for i in bucket)))
        result[arm] = dict(brier=mean(losses[arm]), vs_base=paired(losses[arm], losses["base"]),
                           by_class={v:mean((probs[i]-v)**2 for i in ids if y[i]==v)
                                     for v in sorted(set(y.values()))}, calibration=calibration)
    result["vs_context"] = paired(losses["profile"], losses["context"])
    result["better_on_task"] = (not review["synthetic"] and len(ids)>=30 and
                                len(set(y.values()))==2 and
                                result["profile"]["vs_base"]["interval"][1]<0)
    return result


def write(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, sort_keys=True, allow_nan=False)
    print(path.name, digest(obj))


def read(path, expected=None):
    def unique(pairs):
        require(len(dict(pairs))==len(pairs), "Повтор ключа JSON")
        return dict(pairs)
    obj = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if expected is not None:
        require(digest(obj)==token(expected), "Несовпадение контрольной суммы")
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest="step", required=True)
    for name, args in [("prepare", ("input","folder")), ("seal", ("folder","forecast","output")),
                       ("score", ("review","sealed","review_hash","sealed_hash"))]:
        p = steps.add_parser(name)
        for k in args:
            p.add_argument(k, type=str if k.endswith("_hash") else Path)
    a = parser.parse_args()
    if a.step=="prepare":
        plans, review = prepare(read(a.input))
        a.folder.mkdir(mode=0o700)
        write(a.folder/"review.json",review)
        for arm in ARMS:
            write(a.folder/(arm+".json"),plans[arm])
    elif a.step=="seal":
        plans = {arm:read(a.folder/(arm+".json")) for arm in ARMS}
        write(a.output,predictions(plans,read(a.forecast)))
    else:
        print(json.dumps(evaluate(read(a.review,a.review_hash),read(a.sealed,a.sealed_hash)),
                         indent=2, allow_nan=False))


if __name__=="__main__":
    main()
