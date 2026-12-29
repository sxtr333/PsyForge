"""ICSI meeting study. Only aggregate scores or a prediction commitment leave memory."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
from itertools import groupby
import json
from pathlib import Path
import re
from statistics import fmean
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

SOURCE = 'cf4860245b9ca9c9ed11a66e5a74cfea2a99a686a52f7580aa0a6bc2225895a9'
PLAN = '2393c80e9caca589568df31f7f9635797d2671f512210c65f3e6923f537b4b3d'
KINDS = ('closed', 'open')
MODELS = ('base','context','personal','full')
CUT = 1200


def check(ok):
    if not ok:
        raise ValueError('ICSI archive, protocol or forecast mismatch')


def version():
    path = Path(__file__).resolve()
    doc = path.parents[1]/'docs/studio/v7/meeting-plan.md'
    check(sha256(doc.read_bytes()).hexdigest()==PLAN)
    return dict(archive=SOURCE, plan=PLAN, code=sha256(path.read_bytes()).hexdigest())


@dataclass(frozen=True,repr=False)
class Turn:
    start: Decimal
    stop: Decimal
    who: str
    tag: str


def read_turns(raw, counts):
    check(sha256(raw).hexdigest()==SOURCE)
    meetings=defaultdict(list)
    with ZipFile(BytesIO(raw)) as z:
        paths=sorted(k for k in z.namelist() if k.startswith('ICSI/DialogueActs/') and k.endswith('.xml'))
        check(len(paths)==465)
        for path in paths:
            group=Path(path).name.split('.')[0]
            for el in ET.fromstring(z.read(path)).findall('dialogueact'):
                counts['turns']+=1
                try:
                    start,stop=[Decimal(el.get(k,'')) for k in ('starttime','endtime')]
                except InvalidOperation:
                    counts['bad_time']+=1
                    continue
                if not start.is_finite() or not stop.is_finite() or stop<start:
                    counts['bad_time']+=1
                    continue
                who=el.get('participant')
                check(who)
                meetings[group].append(Turn(start,stop,who,el.get('type','')))
    check(len(meetings)==75)
    return meetings


def question(tag):
    key=re.split(r'[.|]',tag)[-1].split('^')[0]
    return {'qy':'closed','qo':'open','qw':'open'}.get(key)


def outcome(tag):
    if not tag:
        return None
    return int('aa' in re.split(r'[.|]',tag)[0].split('^'))


def exchanges(turns):
    last=None
    until=Decimal('-Infinity')
    for t,items in groupby(sorted(turns,key=lambda x:x.start),key=lambda x:x.start):
        batch=list(items)
        current=batch[0] if len(batch)==1 else None
        if (current and last and last.who!=current.who and until<=t and t-last.stop<=5):
            kind=question(last.tag)
            if kind:
                yield current,kind
        until=max(until,max(x.stop for x in batch))
        last=current


def estimate(history,person,kind):
    own=[y for who,_,y in history if who==person][-6:]
    others={k:[v for who,q,v in history if who!=person and q==k] for k in KINDS}
    if len(own)<2 or min(map(len,others.values()))<2:
        return None
    def smooth(values):
        return (1+sum(values))/(2+len(values))
    base=smooth(others['closed']+others['open'])
    context=smooth(others[kind])
    return dict(base=base,context=context,personal=(sum(own)+4*base)/(4+len(own)),
                full=(sum(own)+4*context)/(4+len(own)))


def select(turns,counts):
    history=[]
    seen=set()
    for target,kind in exchanges(turns):
        if target.start<CUT:
            if target.stop>CUT:
                counts['boundary']+=1
                continue
            y=outcome(target.tag)
            if y is None:
                counts['history_missing']+=1
            else:
                history.append((target.who,kind,y))
            continue
        key=target.who,kind
        if key in seen:
            continue
        seen.add(key)
        p=estimate(history,target.who,kind)
        if p is None:
            counts['short_history']+=1
            continue
        yield target,kind,p


def predictions(meetings,counts):
    data=[]
    labels=[]
    for group,turns in sorted(meetings.items()):
        for turn,kind,p in select(turns,counts):
            # No reply text, duration, label, or adjacency annotation in the prediction.
            data.append(dict(group=group,person=turn.who,time=str(turn.start),kind=kind,p=p))
            labels.append(turn.tag)
    return data,labels


def commitment(data,stamp):
    return sha256(json.dumps([stamp,data],sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def metrics(rows):
    result={}
    for name in MODELS:
        matrix=[[0,0],[0,0]]
        for row,y in rows:
            matrix[y][int(row['p'][name]>=.5)]+=1
        result[name]=dict(brier=fmean((r['p'][name]-y)**2 for r,y in rows),
                          predicted=fmean(r['p'][name] for r,_ in rows),matrix=matrix)
    return dict(n=len(rows),observed=fmean(y for _,y in rows),models=result)


def difference(rows,a,b):
    values=[(r['p'][a]-y)**2-(r['p'][b]-y)**2 for r,y in rows]
    def omit(k):
        keys=[r[k] for r,_ in rows]
        if len(set(keys))<2:
            return None
        scores=[fmean(v for v,key in zip(values,keys) if key!=drop) for drop in set(keys)]
        return [min(scores),max(scores)]
    return dict(delta=fmean(values),without_one_meeting=omit('group'),without_one_speaker=omit('person'))


def score(data,hidden,stamp,lock,counts):
    check(commitment(data,stamp)==lock)
    rows=[]
    for row,tag in zip(data,hidden,strict=True):
        y=outcome(tag)
        if y is None:
            counts['test_missing']+=1
        else:
            rows.append((row,y))
    groups=len({r['group'] for r,_ in rows})
    out=dict(version=stamp,forecast=lock,counts=dict(counts),eligible=len(data),n=len(rows),
             meetings=groups,respondents=len({r['person'] for r,_ in rows}),
             credit='ICSI Meeting Corpus, core annotations v1.0. Janin et al. and Shriberg et al. CC BY 4.0. Aggregate calculations by PsyForge.')
    if len(rows)<20 or groups<2 or len({y for _,y in rows})<2:
        return dict(out,status='insufficient')
    by_kind={}
    for k in KINDS:
        subset=[item for item in rows if item[0]['kind']==k]
        if subset:
            by_kind[k]=metrics(subset)
    pairs=[('full','personal'),('full','context'),('context','base')]
    return dict(out,status='exploratory',overall=metrics(rows),by_kind=by_kind,
                comparisons={a+'-'+b:difference(rows,a,b) for a,b in pairs})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--forecast')
    args=parser.parse_args()
    stamp=version()
    counts=Counter(bad_time=0,boundary=0,history_missing=0,test_missing=0)
    meetings=read_turns(sys.stdin.buffer.read(28_000_001),counts)
    data,hidden=predictions(meetings,counts)
    if args.forecast:
        print(json.dumps(score(data,hidden,stamp,args.forecast,counts),indent=2,allow_nan=False))
    else:
        print(commitment(data,stamp))


if __name__=='__main__':
    main()
