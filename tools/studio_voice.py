"""Estimate person-specific adjustments relative to earlier community choices."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import gzip
import json
from math import exp, fsum, log1p
from pathlib import Path
from statistics import fmean

from tools import studio_casino_predict as ai, studio_transfer as previous
from tools.studio_transfer import DOCS, check, encode, models, original, read, save, sha

PLAN = '3a4e3f957438c731a7733a911e5e85acf7700fde4bd358bc9730e82fa42d915f'
CUT = datetime(2008, 7, 1)
PROMPT = ('Оцени вероятность того, что участник голосования о назначении администратора '
          'Википедии поддержит кандидата. Участник точно голосует. Нейтральный ответ и '
          'возражение считаются отсутствием поддержки. past — его прошлые голосования '
          'от раннего к позднему [голосов за среди других до решения, всего таких голосов, '
          'его выбор 1 за или 0 без поддержки]. now — [голосов за, всего] среди других до '
          'текущего решения. Дай целое число percent от 0 до 100.')


def version():
    check(sha((DOCS/'voice-plan.md').read_bytes()) == PLAN)
    return dict(previous=previous.version(), plan=PLAN, code=sha(Path(__file__).read_bytes()),
                client=sha(Path(ai.__file__).read_bytes()))


def parse(lines, excluded, prefixes):
    for line in lines:
        tag, _, value = line.partition(b':')
        if tag == b'SRC':
            record = {}
        if tag in (b'SRC', b'TGT', b'VOT', b'YEA'):
            record[tag] = value.strip()
        if tag != b'DAT':
            continue
        u,c = (previous.name(record[v]) for v in (b'SRC',b'TGT'))
        if previous.normalized(record[b'SRC']).startswith(tuple(prefixes)):
            excluded.add(u)
        year = int(record[b'YEA'])
        if year < 2008:
            excluded.update((u,c))
        if year != 2008 or not u or not c or u == c:
            continue
        try:
            clock, day, month, yr = value.decode('ascii').split()
            hour, minute = map(int, clock.removesuffix(',').split(':'))
            t = datetime(int(yr), original.MONTHS.index(month)+1, int(day), hour, minute)
        except ValueError:
            continue
        if t.year == year:
            check(record[b'VOT'] in (b'-1',b'0',b'1'))
            yield u,c,t,int(record[b'VOT'] == b'1')


def partition(rows, excluded):
    start, first = {}, {}
    ties, simultaneous = Counter(), Counter()
    for u,c,t,v in sorted(rows,key=lambda r:r[2]):
        if t >= start.setdefault(c,t) + timedelta(days=7):
            continue
        first.setdefault((u,c),(t,v))
        ties[u,c,t] += 1
        simultaneous[u,t] += 1
    peers, people = defaultdict(list), defaultdict(list)
    for (u,c),(t,v) in first.items():
        if int(u,16)%3 == 0:
            if ties[u,c,t] == 1:
                peers[c].append((t,v))
        elif u not in excluded and simultaneous[u,t] == 1:
            people[u].append((t,c,v))
    xs,ys = [],[]
    for u,events in sorted(people.items()):
        past = {}
        for t,c,v in sorted(events):
            votes = [y for stamp,y in peers[c] if stamp < t]
            if len(votes) < 3:
                continue
            now = [sum(votes),len(votes)]
            if t < CUT:
                past[t.date()] = now+[v]
            elif start[c] >= CUT and len(past) >= 2:
                x = dict(past=list(past.values())[-6:], now=now)
                xs.append(x)
                ys.append(dict(key=sha(encode(x)), candidate=c, y=v))
                break
    return xs,ys


def source(folder):
    for name,key in [('votes.gz',original.SOURCE),('check.gz',original.SECOND)]:
        check(sha((folder/name).read_bytes()) == key)
    prefixes = set()
    with gzip.open(folder/'votes.gz') as f:
        seen = previous.prior(f,prefixes)
    with gzip.open(folder/'check.gz') as f:
        return partition(parse(f,seen,prefixes), seen)


def prepare(root, folder):
    stamp = version()
    xs, ys = source(folder)
    n = len(xs)
    groups = len({y['candidate'] for y in ys})
    print(n,groups)
    check(n >= 10 and groups >= 2)
    return save(root/'receipt',dict(version=stamp, n=n, groups=groups,
                inputs=save(root/'inputs',xs), outcomes=save(root/'outcomes',ys)))


def valid(x):
    check(type(x) is dict and set(x)=={'past','now'} and type(x['past']) is list)
    check(2 <= len(x['past']) <= 6)
    for row in x['past']:
        check(type(row) is list and len(row)==3 and type(row[2]) is int and row[2] in (0,1))
    check(type(x['now']) is list and len(x['now'])==2)
    for a,b in [r[:2] for r in x['past']]+[x['now']]:
        check(type(a) is type(b) is int and 0 <= a <= b and 3 <= b <= 100000)


def adjust(p,b):
    check(0 < p < 1 and -6 <= b <= 6)
    return p/(p+(1-p)*exp(-b))


def offset(probs,ys):
    check(2 <= len(probs)==len(ys) <= 6 and all(y in (0,1) for y in ys))
    lo,hi = -6.,6.
    for _ in range(55):
        b = (lo+hi)/2
        if b < fsum(y-adjust(p,b) for p,y in zip(probs,ys)):
            lo = b
        else:
            hi = b
    return (lo+hi)/2


def forecast(x,weights,qwen):
    valid(x)
    def social(s,n):
        return dict(social=s/n, volume=log1p(n))
    ys = [r[2] for r in x['past']]
    features = dict(personal=fmean(ys),last=ys[-1],recent=fmean(ys[-2:]),count=len(ys),
                    **social(*x['now']))
    estimates = original.predict(weights, features)
    estimates['previous'] = estimates.pop('learned')
    probs = [models.predict(weights['context'],social(s,n)) for s,n,_ in x['past']]
    b = offset(probs,ys)
    return dict(key=sha(encode(x)), length=len(ys), offset=b,
                p=dict(learned=adjust(estimates['context'],b),qwen=qwen,**estimates))


def config(api):
    spec=ai.config(api)
    return dict(model=spec['model_digest'],ollama=spec['ollama'],
                request=dict(spec['body'],system=PROMPT))


def inputs(root,key):
    rec = read(root/'receipt',key)
    check(rec['version']==version())
    xs = read(root/'inputs',rec['inputs'])
    check(len(xs)==rec['n'])
    for x in xs:
        valid(x)
    return rec,xs


def compute(xs,spec,answers):
    def offline(endpoint):
        if endpoint=='tags':
            return dict(models=[dict(name=ai.MODEL,digest=spec['model'])])
        check(endpoint=='version')
        return dict(version=spec['ollama'])
    check(config(offline)==spec)

    weights = read(DOCS/'ballots.json',previous.MODEL)['weights']
    return [forecast(x,weights,ai.probability(a)) for x,a in zip(xs,answers,strict=True)]


def predict(folder,key,api=ai.local):
    check({x.name for x in folder.iterdir()} <= {'inputs','receipt','cache'})
    _,xs = inputs(folder,key)
    spec = config(api)
    cache = folder/'cache'
    cache.mkdir(mode=0o700,exist_ok=True)
    check(not cache.is_symlink())
    answers = []
    for x in xs:
        prompt = encode(x).decode()
        file = cache/sha(encode([key,spec,prompt]))
        check(not file.is_symlink())
        if file.exists():
            reply = json.loads(file.read_bytes())
        else:
            result = api('generate',dict(spec['request'],prompt=prompt))
            ai.probability(result)
            reply = {k:result[k] for k in ('model','response','done','done_reason')}
            save(file,reply)
        ai.probability(reply)
        answers.append(reply)
    check(config(api)==spec)
    return save(folder/'forecast',dict(receipt=key,config=spec,answers=answers,
                                      predictions=compute(xs,spec,answers)))


def placebo(rows,labels):
    same,other = [],[]
    for i,(r,label) in enumerate(zip(rows,labels,strict=True)):
        y = label['y']
        loss = [(adjust(r['p']['context'],s['offset'])-y)**2 for j,s in enumerate(rows)
                if i!=j and r['length']==s['length']]
        if loss:
            same.append((r['p']['learned']-y)**2)
            other.append(fmean(loss))
    if not same:
        return None
    return dict(n=len(same),own=fmean(same),other=fmean(other),
                delta=fmean(a-b for a,b in zip(same,other)))


def score(root,folder,key,lock):
    rec,xs = inputs(root,key)
    saved = read(root/'runner'/'forecast',lock)
    check(saved['receipt']==key)
    rows = saved['predictions']
    check(rows==compute(xs,saved['config'],saved['answers']))
    labels = read(root/'outcomes',rec['outcomes'])
    check((xs,labels)==source(folder))
    for r,l in zip(rows,labels,strict=True):
        check(r['key']==l['key'])
    ps = [r['p'] for r in rows]
    y = [r['y'] for r in labels]
    groups=[r['candidate'] for r in labels]
    check(len(set(groups))==rec['groups'])
    report = models.scoring.evaluate(ps,y,dict(candidate=groups))
    main = report['comparisons']['context']['candidate']
    current = [(p['learned']>=.5)==a for p,a in zip(ps,y)]
    old = [(p['context']>=.5)==a for p,a in zip(ps,y)]
    report.update(primary='context', advantage=max(main['interval']+main['leave_one_out'])<0,
                  fixed=sum(a and not b for a,b in zip(current,old)),
                  broken=sum(b and not a for a,b in zip(current,old)),
                  confusion={k:models.matrix([p[k] for p in ps],y) for k in ps[0]},
                  placebo=placebo(rows,labels),version=rec['version'],receipt=key,forecast=lock,
                  model=saved['config']['model'],ollama=saved['config']['ollama'],
                  credit=read(DOCS/'ballots.json',previous.MODEL)['credit'])
    return save(root/'voice.json',report)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--source',type=Path,default=Path('runs/studio/ballots'))
    parser.add_argument('--receipt')
    parser.add_argument('--forecast')
    arg=parser.parse_args()
    check(not arg.forecast or arg.receipt)
    if arg.forecast:
        print(score(arg.root,arg.source,arg.receipt,arg.forecast))
    elif arg.receipt:
        print(predict(arg.root,arg.receipt))
    else:
        print(prepare(arg.root,arg.source))
