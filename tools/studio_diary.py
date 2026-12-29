"""Forecast next-day diary reports with pairwise splits and independently sealed outcomes."""
import argparse
from collections import defaultdict
import csv
import io
import math
from pathlib import Path
import random
from statistics import fmean

from tools.studio_holdout import digest, encode, require, sha, write, read

DOCS = Path(__file__).resolve().parents[1]/'docs/studio/v7'
SOURCE = '72c32ef223d786be878b121d1e3925f7b987b63f2ff875dcba37ec87949beb22'
SCRIPT = '801247d483a2947c5db8145b273ae4c3d81507733f4637012f2d392491977aad'
PLAN = 'c8db4c878c2d09531a10775c35a9b53f20c99155b8ea309f1511abd037d7ad6c'
CHANGE = 'c91afc1899a9c3f6597b48b4d7094c19499813f8a60954f8cb8f394e176fa824'
CREDIT = ('Yarin Szachter, Yael Bar-Shachar, Nirit Soffer-Dudek, Golan Shahar, Eran Bar-Kalifa. '
          'https://doi.org/10.17632/fkg7tz8tnc.1 CC BY 4.0 https://creativecommons.org/licenses/by/4.0/. '
          'Derived paired forecasts of Conflict=1, days 0–20, aggregate errors.')
METHODS = ('joint', 'memory', 'personal', 'last', 'base')


def protocol():
    require(sha((DOCS/'diary-plan.md').read_bytes()) == PLAN)
    require(sha((DOCS/'diary-missing.md').read_bytes()) == CHANGE)
    return dict(source=SOURCE, r=SCRIPT, plan=PLAN, amendment=CHANGE,
                program=sha(Path(__file__).read_bytes()))


def checked(path, key):
    require(sha(path.read_bytes()) == key)
    return read(path)


def select(rows):
    people = {}
    histories = defaultdict(dict)
    couples = defaultdict(set)
    for row in rows:
        pid, cid, drop, day = (row[k] for k in ('ID','Couple','Dropped','DiaryDay'))
        day = int(day)
        require(drop in ('0','1') and pid and cid and day >= 0)
        require(people.setdefault(pid,(cid,drop)) == (cid,drop) and day not in histories[pid])
        histories[pid][day] = row['Conflict']
        if drop == '0':
            couples[cid].add(pid)
    selected = []
    for cid in sorted(couples,key=lambda k:sha(('psyforge-diary-20261226:'+k).encode())):
        require(len(couples[cid]) == 2)
        a,b = [histories[pid] for pid in sorted(couples[cid])]
        common = sorted(a.keys() & b.keys())
        target = next((t for t in range(20,13,-1) if t in common and t-1 in common
                       and sum(i<t for i in common)>=3), None)
        if target is None:
            continue
        days = [d for d in common if d<target]
        def pair(d):
            require(a[d] in ('0','1','NA') and b[d] in ('0','1','NA'))
            return [None if z == 'NA' else int(z) for z in (a[d], b[d])]
        past = [pair(d) for d in days]
        history = [actions for actions in past if None not in actions]
        require(None not in past[-1] and len(history)>=3)
        selected.append((history,pair(target),len(days)-len(history)))
    return selected, dict(people=len(people), retained=len(couples), eligible=len(selected),
                          missing_days=sum(v[2] for v in selected))


def prepare(root):
    raw = (root/'merged.csv').read_bytes()
    require(sha(raw)==SOURCE and sha((root/'analysis.R').read_bytes())==SCRIPT)
    selected, info = select(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    require(info == dict(people=173,retained=76,eligible=70,missing_days=6))
    train = [[x,y] for x,y,_ in selected[:35]]
    test = [x for x,_,_ in selected[35:]]
    labels = [y for _,y,_ in selected[35:]]
    require(sum(y.count(None) for _,y in train)==sum(y.count(None) for y in labels)==1)
    folder = root/'blind'
    folder.mkdir(mode=0o700)
    receipt = dict(protocol=protocol(), counts=info,
                   inputs=write(folder/'inputs.json',dict(train=train,test=test)),
                   labels=write(root/'outcomes.json',labels))
    return write(folder/'receipt.json',receipt)


def features(history, side):
    require(side in (0,1) and len(history)>=3 and
            all(len(x)==2 and all(type(v) is int and v in (0,1) for v in x) for x in history))
    mine, other = history[-1][side], history[-1][1-side]
    return [1,mine,fmean(x[side] for x in history[:-1]),other,
            fmean(x[1-side] for x in history[:-1]),mine*other]


def targets(rows, missing):
    for i,y in enumerate(rows):
        require(len(y)==2 and all(v in (0,1,None) for v in y))
        if missing is None and None in y:
            continue
        for j,v in enumerate(y):
            yield i,j,missing if v is None else v


def fit(rows, missing=None):
    import numpy as np
    samples = list(targets([y for _,y in rows],missing))
    x = np.asarray([features(rows[i][0],j) for i,j,_ in samples])
    y = np.asarray([v for _,_,v in samples])
    require(set(y) == {0,1})
    weights = dict(base=float(y.mean()),n=len(y))
    for name,d in [('memory',3),('joint',6)]:
        X = x[:,:d]
        beta = np.zeros(d)
        penalty = np.eye(d)
        penalty[0,0] = 0
        for _ in range(60):
            p = np.exp(-np.logaddexp(0,-X@beta))
            grad = X.T@(p-y) + penalty@beta
            if np.max(np.abs(grad))<1e-10:
                break
            beta -= np.linalg.solve(X.T@((p*(1-p))[:,None]*X)+penalty,grad)
        else:
            raise ArithmeticError('No convergence')
        weights[name] = beta.tolist()
    return weights


def predict(weights, history, side):
    x = features(history,side)
    def logit(name, length):
        require(len(weights[name])==length)
        z = math.fsum(c*v for c,v in zip(weights[name],x[:length],strict=True))
        require(math.isfinite(z))
        return 1/(1+math.exp(-z)) if z>=0 else math.exp(z)/(1+math.exp(z))
    return dict(joint=logit('joint',6),memory=logit('memory',3),
                personal=fmean(a[side] for a in history),last=x[1],base=weights['base'])


def estimate(folder, key):
    receipt = checked(folder/'receipt.json',key)
    require(receipt['protocol']==protocol())
    inputs = checked(folder/'inputs.json',receipt['inputs'])
    require(set(inputs)=={'train','test'} and len(inputs['train'])==len(inputs['test'])==35)
    models = {name:fit(inputs['train'],v) for name,v in [('main',None),('zero',0),('one',1)]}
    outputs = {name:[[predict(w,x,j) for j in (0,1)] for x in inputs['test']] for name,w in models.items()}
    return write(folder/'forecasts.json',dict(receipt=key,models=models,outputs=outputs))


def interval(diffs):
    n = len(diffs)
    require(n>=2)
    rng = random.Random(73046)
    samples = sorted(sum(rng.choices(diffs,k=n))/n for _ in range(5000))
    worst = (sum(diffs)-min(diffs))/(n-1)
    return dict(delta=fmean(diffs), interval=[samples[125],samples[4874]],
                leave_one_out_max=worst, advantage=bool(samples[4874]<0 and worst<0))


def summarize(outputs, outcomes):
    require(len(outputs)==len(outcomes))
    rows = [(outputs[i][j],v) for i,j,v in targets(outcomes,None)]
    require(len(rows)>=4)
    for p,_ in rows:
        require(set(p)==set(METHODS) and all(0<=v<=1 for v in p.values()))
    losses = {k:[(p[k]-y)**2 for p,y in rows] for k in METHODS}
    results, comparisons = {}, {}
    for k, loss in losses.items():
        matrix = [[0,0],[0,0]]
        for p,y in rows:
            matrix[y][int(p[k]>=.5)]+=1
        results[k] = dict(matrix=matrix, brier=fmean(loss), predicted=fmean(p[k] for p,_ in rows),
                          accuracy=(matrix[0][0]+matrix[1][1])/len(rows))
        if k!='joint':
            diff = [x-y for x,y in zip(losses['joint'],loss,strict=True)]
            comparisons[k] = interval([(a+b)/2 for a,b in zip(diff[::2],diff[1::2],strict=True)])
    def subgroup(changed):
        ids = [i for i,(p,y) in enumerate(rows) if (p['last']!=y)==changed]
        return dict(n=len(ids),brier={k:fmean(vals[i] for i in ids) for k,vals in losses.items()} if len(ids)>=10 else None)
    return dict(n=len(rows),pairs=len(rows)//2,observed=fmean(y for _,y in rows),models=results,
                comparisons=comparisons,primary='memory',changed=subgroup(True),stable=subgroup(False))


def score(root, key, forecast):
    folder = root/'blind'
    receipt = checked(folder/'receipt.json',key)
    require(receipt['protocol']==protocol())
    sealed = checked(folder/'forecasts.json',forecast)
    require(sealed['receipt']==key and set(sealed['models'])==set(sealed['outputs'])=={'main','zero','one'})
    inputs = checked(folder/'inputs.json',receipt['inputs'])
    for name,w in sealed['models'].items():
        require(w['n']==(68 if name=='main' else 70))
        require(sealed['outputs'][name]==[[predict(w,x,j) for j in (0,1)] for x in inputs['test']])
    labels = checked(root/'outcomes.json',receipt['labels'])
    results = summarize(sealed['outputs']['main'],labels)
    require(results['pairs']==34)
    scenarios = []
    for name in ('zero','one'):
        for v in (0,1):
            rows = [(sealed['outputs'][name][i][j],y) for i,j,y in targets(labels,v)]
            scenarios.append(fmean((p['joint']-y)**2-(p['memory']-y)**2 for p,y in rows))
    return dict(**results,protocol=protocol(),receipt=key,forecast=forecast,counts=receipt['counts'],
                missing_bounds=[min(scenarios),max(scenarios)],training_pairs=34,credit=CREDIT,
                exploratory=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['prepare','predict','score'])
    parser.add_argument('folder',type=Path)
    parser.add_argument('--key')
    parser.add_argument('--forecast')
    args = parser.parse_args()
    if args.stage=='prepare':
        print(prepare(args.folder))
    elif args.stage=='predict':
        print(estimate(args.folder,args.key))
    else:
        print(write(args.folder/'score.json',score(args.folder,args.key,args.forecast)))
