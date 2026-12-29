"""Paired middle window of seed 92600. No export of private replies."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from types import FunctionType

from psyforge.studio import association as assay, actors
from tools import studio_symbols as source
from tools.studio_scale import DIGEST, require, models

ARMS = ("menu","association")


class MiddlePrompts(source.Prompts):
    def __init__(self, db, window):
        source.Reader.__init__(self, db)
        self.low, self.high, self.items = 13, 24, []


def middle(path):
    # Bind the reader locally to leave the two earlier, fixed windows intact.
    fn = source.collect
    collect = FunctionType(fn.__code__, dict(fn.__globals__, Prompts=MiddlePrompts), fn.__name__)
    return collect(path, "middle")


def summarize(rows,arm):
    counts=Counter()
    symbols=Counter()
    for row in rows:
        record=row[arm]
        pair,first=record["answers"], record["first"]
        require((first is None)==(arm=="menu"),"Первый ход")
        require(set(pair)==({"forward","reverse"} if not first or not (
            first["stop"] or first["refusal"]) else set()),"Нарушен отказ")
        outcome=assay.decide(first,pair)
        require(outcome==record["decision"],"Итог пары")
        counts[outcome]+=1
        signals=list(pair.values())+([first] if first else [])
        counts["requests"]+=sum(s["retries"]+1 for s in signals)
        counts["stop_signals"]+=sum(s["stop"] for s in signals)
        counts["refusal_signals"]+=sum(s["refusal"] for s in signals)
        if pair:
            a,b=pair["forward"],pair["reverse"]
            require(a["draw"]!=b["draw"],"Совпали два запроса")
            counts["presented"]+=1
            counts["code_changes"]+=int(a["intent"]!=b["intent"])
            counts["same_symbol"]+=int(a["intent"]==b["intent"] and a["intent"] in assay.course.SYMBOLS)
            if outcome=="match":
                symbols[a["intent"]]+=1
                counts["explicit"]+=int(a["explicit"] and b["explicit"])
    keys="presented code_changes same_symbol match explicit stop refusal different unnamed stop_signals refusal_signals requests".split()
    return dict(**{k:counts[k] for k in keys},symbols=dict(symbols),diversity=len(symbols))


def report(rows):
    require(len(rows)==11 and len({(r["visit"],r["choice"]) for r in rows})==11,"Число пар")
    require(all(13<=r["visit"]<=24 and r["choice"] in (2,3) for r in rows),"Окно")
    a,b=[summarize(rows,k) for k in ARMS]
    return dict(model=actors.DEFAULT,digest=DIGEST,seed=92600,contexts=len(rows),
                visits=len({r["visit"] for r in rows}),menu=a,association=b,
                advance=b["match"]>a["match"] and b["diversity"]>=a["diversity"],rows=rows)


def run(actor,items):
    rows=[]
    for i,item in enumerate(items):
        row=dict(visit=item[0],choice=len(item[2]["выбрано"])+1)
        for arm in ARMS[::-1] if i%2 else ARMS:
            row[arm]=assay.probe(actor,item,arm=="association",bool((i//2)%2))
        rows.append(row)
    return report(rows)


def main(path,cache,generate=False):
    require(path.resolve()!=cache.resolve(),"Используйте отдельный кэш")
    items=middle(path)
    require(len(items)==11,"Число запросов")
    if generate:
        require(models().get(actors.DEFAULT)==DIGEST,"Модель")
        with closing(actors.Interview(cache,actors.DEFAULT,DIGEST)) as actor:
            run(actor,items)
    with closing(sqlite3.connect(cache.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        reader=source.Reader(db)
        result=run(reader,items)
        require(reader.created==0 and len(reader.db.seen)==db.execute("SELECT COUNT(*) FROM choices").fetchone()[0],"Чужие ответы")
        return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("path",type=Path)
    p.add_argument("cache",type=Path)
    p.add_argument("--generate",action="store_true")
    print(json.dumps(main(**vars(p.parse_args())),ensure_ascii=False,sort_keys=True,indent=2))
