"""Exploratory round-10 diagnostics. Read sealed outputs only, no inference."""
import argparse
from collections import defaultdict
import json
from math import fsum, isclose
from pathlib import Path
from statistics import mean

from tools.studio_cooperation import check, save, sha
from tools.studio_cooperation_score import score

PLAN = "39da860eef255acecdd84fe83a8dc5a708dda22904e67f91ac314807a60be9ce"
MODELS = ("history", "personal", "situation", "frequency")
PARTS = ("brier", "bias", "squared_bias", "variance", "minus_twice_covariance",
         "calibration", "resolution", "bin_residual")


def decompose(pairs):
    """Both decompositions use empirical averages, with no small-sample correction."""
    n = len(pairs)
    check(n > 0 and all(0 <= p <= 1 and y in (0, 1) for p, y in pairs))
    pred = fsum(p for p, _ in pairs) / n
    obs = sum(y for _, y in pairs) / n
    var = fsum((p-pred)**2 for p, _ in pairs) / n
    cross = -2 * fsum((p-pred)*(y-obs) for p, y in pairs) / n
    uncertainty = obs * (1-obs)
    brier = fsum((p-y)**2 for p, y in pairs) / n
    bins = defaultdict(list)
    for p, y in pairs:
        bins[min(4, int(p * 5))].append((p, y))
    cal = res = grouped = 0.
    for block in bins.values():
        u = fsum(p for p, _ in block) / len(block)
        v = sum(y for _, y in block) / len(block)
        cal += len(block)/n * (u-v)**2
        res += len(block)/n * (v-obs)**2
        grouped += fsum((u-y)**2 for _, y in block) / n
    check(isclose(brier, (pred-obs)**2+var+uncertainty+cross, abs_tol=1e-12))
    check(isclose(grouped, cal-res+uncertainty, abs_tol=1e-12))
    return dict(forecast=pred, observed=obs, brier=brier, bias=pred-obs,
                squared_bias=(pred-obs)**2, variance=var, minus_twice_covariance=cross,
                uncertainty=uncertainty, calibration=cal, resolution=res, bin_residual=brier-grouped)


def compare(rows):
    results = {m:decompose([(r[m], r["y"]) for r in rows]) for m in MODELS}
    differences = {m:{k:results["history"][k]-results[m][k] for k in PARTS}
                   for m in MODELS[1:]}
    strata = {}
    for lo, hi in [(0, 3), (4, 5), (6, 9)]:
        group = [r for r in rows if lo <= r["count"] <= hi]
        if len(group) < 10:
            continue
        a, b = [decompose([(r[m], r["y"]) for r in group]) for m in ("history", "personal")]
        delta = a["brier"]-b["brier"]
        strata[f"{lo}-{hi}"] = dict(n=len(group), history=a["forecast"], personal=b["forecast"],
                                     observed=a["observed"], delta=delta,
                                     contribution=delta*len(group)/len(rows))
    return dict(models=results, differences=differences, strata=strata)


def diagnostic(rows):
    groups = sorted({r["session"] for r in rows})
    check(len(groups) >= 2)
    result = compare(rows)
    subs = [compare([r for r in rows if r["session"] != g]) for g in groups]
    def sensitivity(full, values):
        return dict(low=min(values), high=max(values), opposite=sum(full*x < 0 for x in values))
    leave = {m:{k:sensitivity(v, [r["differences"][m][k] for r in subs]) for k,v in diff.items()}
             for m,diff in result["differences"].items()}
    strata = {s:{k:sensitivity(v[k], [r["strata"][s][k] for r in subs])
                 for k in ("delta", "contribution")} for s,v in result["strata"].items()
              if all(s in r["strata"] for r in subs)}
    return dict(**result, n=len(rows), groups=len(groups), leave_one_out=leave,
                strata_leave_one_out=strata, exploratory=True)


def analyse(root, reference):
    key, receipt = reference["forecast"], reference["receipt"]
    check(score(root, key, receipt)==reference, "Не совпала первичная оценка")
    def verified(path, stamp):
        raw = path.read_bytes()
        check(sha(raw)==stamp, "Не совпала контрольная сумма")
        return json.loads(raw)
    visible = verified(root/"blind"/"inputs", reference["manifest"]["inputs"])
    forecasts = verified(root/"blind"/"sealed", key)["predictions"]
    labels = verified(root/"labels", reference["manifest"]["labels"])
    base = mean(x["y"] for x in labels if not x["test"])
    test = [x for x in labels if x["test"]]
    rows = []
    for item,label,pred in zip(visible,test,forecasts,strict=True):
        check(len(item["history"])==9)
        count = sum(x[2]=="C" for x in item["history"])
        rows.append(dict(session=label["session"],y=label["y"],count=count,personal=count/9,
                         history=pred["history"],situation=pred["situation"],frequency=base))
    result = diagnostic(rows)
    check(result["n"]==358 and result["groups"]==30)
    for m in MODELS:
        check(isclose(result["models"][m]["brier"],reference["brier"][m],abs_tol=1e-12))
        if m!="history":
            interval = result["leave_one_out"][m]["brier"]
            check(all(isclose(interval[k],v,abs_tol=1e-12)
                      for k,v in zip(("low","high"),reference["compared"][m]["leave_one_out"],strict=True)))
    return dict(**result,forecast=key,receipt=receipt,plan=PLAN,license=reference["license"],
                attribution=reference["attribution"],changes="Brier decompositions and group deletion ranges",
                diagnostic_script=sha(Path(__file__).read_bytes()))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("reference",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    print(save(args.output,analyse(args.directory,json.loads(args.reference.read_bytes()))))
