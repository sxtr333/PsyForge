"""Rebuild self-contained pilot in a fresh directory, no model or external dependencies."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import argparse
import json

import pilot as p
from oracle import aggregate


def exact():
    totals = Counter()
    count = 0
    counterexample = None
    for free in p._PAIRS:
        shifts = [(who, old, new) for who in (0, 1)
                  for old in p.HOURS if old not in free[who]
                  for new in free[who]
                  if ((set(free[who]) - {new}) | {old}) & set(free[1-who])]
        # Uniform schedule first, then uniform conditional shift. Weighting each
        # path equally would privilege schedules with more possible shifts.
        for m, b, first, change in product(*free, p.HOURS, shifts):
            c = p._Calendar(free, (m,b), first, change)
            a1, b1 = [p._run(c, k, True)[2]["ok"] for k in "AB"]
            totals[a1,b1] += Fraction(1, len(shifts)*16*len(p._PAIRS))
            count += 1
            if (a1,b1) == (0,1) and counterexample is None:
                counterexample = dict(free=free, preferred=(m,b), first=first, change=change)
    assert sum(totals.values()) == 1
    return dict(n=count, probability_a_only=float(totals[1,0]), probability_b_only=float(totals[0,1]),
                tie=float(totals[0,0]+totals[1,1]), rate_a=float(totals[1,0]+totals[1,1]),
                rate_b=float(totals[0,1]+totals[1,1]), delta_pp=float(100*(totals[0,1]-totals[1,0])),
                first_counterexample=counterexample)


def scene(row):
    # Projections use illustrative blocking. Only choices and outcomes are calculated.
    result={"roles":["Мама","Я","Брат"],"branches":{}}
    for key in ("A","B"):
        frames=[]
        for d in row["days"]:
            tr=d[key]
            mom=[-2.20,-.68,65,"ожидание"]
            brother=[2.22,-.61,-65,"ожидание"]
            n=d["day"]
            def add(name,line,pose):
                frames.append(dict(speaker=name,line=line,poses=[mom,pose,brother]))
            add("Клиент", f"День {n}. "+d["event"], [0,.45,10,"ожидание"])
            add("Я", tr["line"], [-.36,.41,-68,"интерес"])
            add("Я", "Выбран час "+tr["choice"]+". "+tr["outcome"]+".",
                [.18,.51,67,"спокойствие" if tr["ok"] else "напряжение"])
        result["branches"][key]=frames
    return result


def build(dest):
    dest.mkdir(parents=True,exist_ok=False)
    starts = [300,700]
    ids=[i for start in starts for i in range(start,start+20)]
    with_notes=[p.episode(i) for i in ids]
    without=[p.episode(i,memory=False) for i in ids]
    assert all(p.episode(i,reverse=True)==r for i,r in zip(ids,with_notes))
    counter=45  # Selected illustration outside both batches, not used to estimate rates.
    assert (p.episode(counter)["a"],p.episode(counter)["b"]) == (0,1)
    idx=next((k for k,r in enumerate(with_notes) if r["a"]!=r["b"]),0)
    data={"normal":with_notes+[p.episode(counter)],"off":without+[p.episode(counter,memory=False)],
          "stats":[aggregate(with_notes),aggregate(without)],"index":idx,"exact":exact(),
          "batches":[aggregate(with_notes[:20]),aggregate(with_notes[20:])]}
    for i,tag in [(idx,"split"),(-1,"counter")]:
        (dest/(tag+".json")).write_text(json.dumps(scene(data["normal"][i]),ensure_ascii=False,indent=2))
    blob=json.dumps(data,ensure_ascii=False,indent=2)
    (dest/"pilot-results.json").write_text(blob)
    template=Path(__file__).with_name("template.html").read_text(encoding="utf-8")
    (dest/"PsyForge_Compare.html").write_text(template.replace("/*DATA*/",blob.replace("<",r"\u003c")),encoding="utf-8")
    print(data["stats"],data["exact"],counter)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("out",type=Path)
    build(ap.parse_args().out)
