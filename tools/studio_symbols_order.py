"""Exploratory order sensitivity on the original early selection prompts only."""
import argparse
from collections import Counter
from contextlib import closing
from itertools import combinations
import json
from pathlib import Path
import sqlite3

from tools import studio_symbols as base
from tools.studio_scale import require, DIGEST, models
from psyforge.studio import actors


def pair(item, actor, reverse):
    _,task,view,codes,seed,_=item
    order = [*reversed(codes[:-1]),codes[-1]] if reverse else codes
    return actor.ask("Клиент",task+base.added(view["выбрано"],order),view,codes,seed)


def study(items, first, second):
    totals={k:Counter() for k in ("list","repeat","reverse")}
    codes={k:Counter() for k in totals}
    changes={a+"_"+b:dict(code=0,text=0) for a,b in combinations(totals,2)}
    rows=[]
    for i,item in enumerate(items):
        visit,_,view,options,_,_=item
        answers={"list":pair(item,first,False)}
        for reverse in ((False,True) if i%2==0 else (True,False)):
            answers["reverse" if reverse else "repeat"]=pair(item,second,reverse)
        require(answers["list"]["draw"]==answers["repeat"]["draw"]!=answers["reverse"]["draw"],"Порядок")
        row=dict(visit=visit,choice=len(view["выбрано"])+1)
        for arm,x in answers.items():
            codes[arm][x["intent"]]+=1
            flags=base.classify(x,view["выбрано"],options)
            totals[arm].update({k:int(v) for k,v in flags.items() if k not in ("stamp","draw")})
            row[arm]=dict(flags,intent=x["intent"],text_stamp=actors.sha(x["line"]))
        for a,b in combinations(totals,2):
            changes[a+"_"+b]["code"]+=int(answers[a]["intent"]!=answers[b]["intent"])
            changes[a+"_"+b]["text"]+=int(answers[a]["line"]!=answers[b]["line"])
        rows.append(row)
    return dict(pairs=len(items),changes=changes,frequencies=codes,totals=totals,rows=rows)


def probe(path, early, cache, generate=False):
    require(len({p.resolve() for p in (path,early,cache)})==3,"Нужны отдельные базы")
    items=base.collect(path,"early")
    with closing(sqlite3.connect(early.resolve().as_uri()+"?mode=ro",uri=True)) as original:
        if generate:
            require(models().get(actors.DEFAULT)==DIGEST,"Другая модель")
            with closing(actors.Interview(cache,actors.DEFAULT,DIGEST)) as actor:
                study(items,base.Reader(original),actor)
        with closing(sqlite3.connect(cache.resolve().as_uri()+"?mode=ro",uri=True)) as stored:
            return study(items,base.Reader(original),base.Reader(stored))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for arg in ("path","early","cache"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("--generate",action="store_true")
    print(json.dumps(probe(**vars(parser.parse_args())),ensure_ascii=False,indent=2,sort_keys=True))
