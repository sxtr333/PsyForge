"""Independent replay of the sealed 2008 vote forecasts from anonymous summaries."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import exp, fsum, isclose, log
from pathlib import Path
from random import Random
from statistics import fmean

DOCS = Path(__file__).resolve().parents[1] / 'docs/studio/v7'
RECEIPT = '932926f07d5beefcd0662cff803bb834da368db13db61ffa16f095f7a2107296'
FORECAST = 'eb61bc927b42899af862533a1719bf8634972ee88803f0691dbf57a019f0740c'


def check(value, name):
    if not value:
        raise ValueError('Voice verification failed: ' + name)


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode()).hexdigest()


def pinned(path, checksum):
    blob = path.read_bytes()
    check(sha256(blob).hexdigest() == checksum, path.name)
    return json.loads(blob)


def compare(saved, expected, field):
    if isinstance(expected, dict):
        check(type(saved) is dict and saved.keys() == expected.keys(), field)
        for k,v in expected.items():
            compare(saved[k],v,field+'.'+k)
    elif isinstance(expected, list):
        check(type(saved) is list and len(saved) == len(expected), field)
        for a,b in zip(saved, expected):
            compare(a,b,field)
    elif type(expected) is float:
        check(type(saved) in (float,int) and isclose(saved,expected,abs_tol=1e-12,rel_tol=0),field)
    else:
        check(type(saved) is type(expected) and saved == expected, field)


def logistic(z):
    return 1/(1+exp(-z))


def estimate(x, model, response):
    def logit(k, vote, **more):
        s,n = vote[:2]
        data = dict(social=s/n,volume=log(1+n),**more)
        return model[k]['bias']+fsum(data[f]*w for f,w in model[k]['coefficients'].items())

    history = x['past']
    ys = [row[2] for row in history]
    logits = [logit('context', row) for row in history]
    now = logit('context', x['now'])
    # Fit the penalized intercept with Newton's method rather than bisection.
    b = 0.
    for _ in range(25):
        ps = [logistic(t+b) for t in logits]
        derivative = b + fsum(ps) - sum(ys)
        if abs(derivative) < 1e-14:
            break
        b -= derivative / (1+fsum(p*(1-p) for p in ps))
    else:
        raise ValueError('Personal intercept did not converge')
    check(response['model'] == 'qwen2.5:14b-instruct' and response['done'] is True
          and response['done_reason'] == 'stop', 'Qwen response')
    reply = json.loads(response['response'])
    check(set(reply) == {'percent'} and type(reply['percent']) is int
          and 0 <= reply['percent'] <= 100, 'Qwen probability')
    info = dict(count=len(ys),recent=fmean(ys[-2:]),last=ys[-1],personal=fmean(ys))
    p = dict(learned=logistic(now+b),context=logistic(now),
             history=logistic(logit('history', x['now'], **info)),
             previous=logistic(logit('learned', x['now'], **info)),
             base=model['base'],personal=fmean(ys),last=ys[-1],qwen=reply['percent']/100)
    return dict(key=digest(x),length=len(ys),offset=b,p=p),now


def interval(deltas, groups):
    by_group = defaultdict(list)
    for d,c in zip(deltas,groups,strict=True):
        by_group[c].append(d)
    size = len(by_group)
    totals = [(fsum(v),len(v)) for _,v in sorted(by_group.items())]
    # The same seed and paired resampling order as in the plan.
    rng = Random(73046)
    draws = []
    for _ in range(5000):
        sample = [totals[int(rng.random()*size)] for _ in range(size)]
        values, counts = zip(*sample)
        draws.append(fsum(values) / sum(counts))
    draws.sort()
    omit = [(fsum(deltas)-s)/(len(groups)-n) for s,n in totals]
    return dict(groups=size,delta=fmean(deltas),interval=[draws[125],draws[4874]],
                leave_one_out=[min(omit),max(omit)])


def metrics(rows, labels, logits):
    y = [item['y'] for item in labels]
    groups = [item['candidate'] for item in labels]
    probs = {k:[r['p'][k] for r in rows] for k in rows[0]['p']}
    losses = {k:[(a-p)**2 for a,p in zip(y,ps)] for k,ps in probs.items()}
    changed = [int(a!=v) for a,v in zip(y,probs['last'])]
    models, confusion, comparisons = {},{},{}
    for k,ps in probs.items():
        counts = Counter((a,int(p>=.5)) for a,p in zip(y,ps))
        confusion[k] = [[counts[a,p] for p in (0,1)] for a in (0,1)]
        switch = [abs(p-v) for p,v in zip(ps,probs['last'])]
        models[k] = dict(accuracy=(counts[0,0]+counts[1,1])/len(y),
                         brier=fmean(losses[k]),predicted=fmean(ps),change_rate=fmean(switch),
                         change_brier=fmean((s-d)**2 for s,d in zip(switch,changed)))
        if k != 'learned':
            delta = [a-b for a,b in zip(losses['learned'],losses[k])]
            comparisons[k] = dict(candidate=interval(delta,groups))

    def subset(ids):
        if len(ids) < 10:
            return None
        return dict(n=len(ids),observed=fmean(y[i] for i in ids),
                    predicted=fmean(probs['learned'][i] for i in ids),
                    brier={k:fmean(err[i] for i in ids) for k,err in losses.items()})

    def correct(k,i):
        return int(probs[k][i]>=.5)==y[i]

    indices = range(len(y))
    bins = [subset([i for i in indices if min(int(probs['learned'][i]*5),4)==j])
            for j in range(5)]
    effects = [int(correct('learned',i))-int(correct('context',i)) for i in indices]
    own, other = [],[]
    for i in indices:
        alternatives = [logistic(logits[i]+rows[j]['offset']) for j in indices
                        if j!=i and rows[i]['length']==rows[j]['length']]
        if alternatives:
            own.append(losses['learned'][i])
            other.append(fmean((p-y[i])**2 for p in alternatives))
    placebo = None
    if own:
        placebo = dict(n=len(own),own=fmean(own),other=fmean(other),delta=fmean(own)-fmean(other))
    main = comparisons['context']['candidate']
    return dict(n=len(y), observed=fmean(y),change_rate=fmean(changed), models=models,
                changed=subset([i for i in indices if changed[i]]),
                stable=subset([i for i in indices if not changed[i]]),
                calibration=bins,confusion=confusion,comparisons=comparisons,primary='context',
                fixed=effects.count(1),broken=effects.count(-1),placebo=placebo,
                advantage=main['interval'][1]<0 and main['leave_one_out'][1]<0)


def verify(root):
    report = json.loads((root/'voice.json').read_bytes())
    manifest = pinned(root/'receipt', RECEIPT)
    stamp = manifest['version']
    check(sha256((DOCS/'voice-plan.md').read_bytes()).hexdigest()==stamp['plan'],'plan')
    source = pinned(DOCS/'ballots.json',stamp['previous']['model'])
    inputs = pinned(root/'inputs',manifest['inputs'])
    sealed = pinned(root/'runner'/'forecast',FORECAST)
    check(sealed['receipt']==RECEIPT,'forecast receipt')
    answers = sealed['answers']
    check(len(inputs)==manifest['n']>=10,'input count')
    rows,logits = zip(*(estimate(x,source['weights'],a)
                        for x,a in zip(inputs,answers,strict=True)))
    compare(sealed['predictions'],list(rows),'forecasts')
    labels = pinned(root/'outcomes',manifest['outcomes'])
    for item,row in zip(labels,rows,strict=True):
        check(item['key']==row['key'],'outcome order')
    check(len({item['candidate'] for item in labels})==manifest['groups']>=2,'candidates')
    expected = metrics(rows,labels,logits)
    expected.update(version=stamp,receipt=RECEIPT,forecast=FORECAST,
                    model=sealed['config']['model'],ollama=sealed['config']['ollama'],
                    credit=source['credit'])
    compare(report,expected,'report')
    return dict(verified=True,forecast=FORECAST,accounts=len(rows),candidates=manifest['groups'],
                models=len(expected['models']),comparisons=len(expected['comparisons']),
                replacement_cases=expected['placebo']['n'] if expected['placebo'] else 0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    print(json.dumps(verify(parser.parse_args().root),indent=2))
