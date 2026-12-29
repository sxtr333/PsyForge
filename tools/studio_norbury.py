"""Effort-choice prediction across independent experiments from Zenodo 10651659."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
import json
from math import exp, fsum, isfinite, sqrt
from pathlib import Path
from random import Random
from statistics import fmean

DOCS = Path('docs/studio/v7')
PLAN = '7b9d9b489a78a74f386f6303aad806336050733e44cc88de277142c4653c858a'
FILES = {'t1.csv': '72b39667662d90806e77dd72466a9de27fca53c79302f22b6b17b5ec088ebb9e',
         't2.csv': '0f62609ba4dd196a7fd152c20f4083d218388c370cb0932d5c178a2d32647589'}
METHODS = ('full', 'no_history', 'no_group')
GROUPS = ('control', 'planning')
CREDIT = ('Agnes Norbury, https://doi.org/10.5281/zenodo.10651659, '
          'https://creativecommons.org/licenses/by/4.0/. Re-encoded choice, '
          'fitted models and aggregate results of an independent prediction task.')


def check(condition):
    if not condition:
        raise ValueError('Ошибка данных или нарушение плана Norbury')


def sha(raw):
    return sha256(raw).hexdigest()


def encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def save(path, value):
    raw = encode(value)
    with path.open('xb') as f:
        f.write(raw)
    return sha(raw)


def read(path, key):
    raw = path.read_bytes()
    check(sha(raw) == key)
    return json.loads(raw)


def protocol():
    check(sha((DOCS/'norbury-plan.md').read_bytes()) == PLAN)
    return dict(plan=PLAN, files=FILES, runner=sha(Path(__file__).read_bytes()))


def trial(row):
    rewards = [int(row['trialReward'+k]) for k in '12']
    effort = [float(row['trialEffortPropMax'+k]) for k in '12']
    check(all(e in (.2, .35, .55, .75, .95) for e in effort) and effort[0] != effort[1])
    check(all(1 <= v <= 8 for v in rewards))
    hard = int(effort[1] > effort[0])
    check(row['choice'] in ('route 1', 'route 2'))
    y = int(row['choice'] == 'route '+str(hard+1))
    check(row['higherEffChosen'] == str(y))
    return [rewards[hard]-rewards[1-hard], round(abs(effort[0]-effort[1]), 2), effort[hard], hard], y


def extract(rows):
    people, aliases = {}, {}
    for row in rows:
        uid, identity = row['uid'], row['ID']
        group, task, i = row['group'], int(row['taskNo']), int(row['trialNo'])
        check(uid and identity and aliases.setdefault(identity, uid) == uid)
        check(group in GROUPS and task in (1, 2) and 0 <= i < 44)
        check(row['condition'] == ('baseline' if task == 1 else group))
        g, code, data = people.setdefault(uid, (group, identity, {}))
        check(group == g and code == identity and (task, i) not in data)
        data[task, i] = trial(row)
    inputs, outcomes = [], []
    for group, _, data in people.values():
        check(len(data) == 88)
        history = [[*data[1,i][0], data[1,i][1]] for i in range(44)]
        item = dict(group=group, history=history, offers=[data[2,i][0] for i in range(44)])
        inputs.append(item)
        outcomes.append(dict(key=sha(encode(item)), y=[data[2,i][1] for i in range(44)]))
    return set(people), inputs, outcomes


def prepare(root):
    batches = []
    for name, key in FILES.items():
        raw = (root/name).read_bytes()
        check(sha(raw) == key)
        batches.append(extract(csv.DictReader(io.StringIO(raw.decode()))))
    (train, x, y), (test, visible, hidden) = batches
    check(train.isdisjoint(test) and len(train) == 100 and len(test) == 102)
    check(Counter(v['group'] for v in x) == dict(control=41, planning=59))
    check(Counter(v['group'] for v in visible) == dict(control=52, planning=50))
    folder = root/'blind'
    folder.mkdir(mode=0o700)
    record = dict(protocol=protocol(), training=save(folder/'training', [x,y]),
                  visible=save(folder/'inputs', visible), hidden=save(root/'outcomes', hidden))
    return save(folder/'receipt', record)


def features(item):
    check(set(item) == {'group','history','offers'} and item['group'] in GROUPS)
    h, offers, g = item['history'], item['offers'], int(item['group'] == 'planning')
    check(len(h) == len(offers) == 44 and all(len(t)==5 and t[4] in (0,1) for t in h))
    personal = fmean(a[4] for a in h)
    recent = fmean(a[4] for a in h[-11:])
    for dr, de, high, side in offers:
        matches = [a[4] for a in h if a[:2] == [dr,de]]
        similar = (sum(matches)+4*personal)/(len(matches)+4)
        situation = [dr, de, high, side, dr*de]
        memory = [personal, personal*dr, personal*de, similar, recent]
        arm = [g, g*dr, g*de]
        yield dict(full=situation+memory+arm, no_history=situation+arm,
                   no_group=situation+memory, personal=personal, similar=similar)


def logit(z):
    if z >= 0:
        return 1/(1+exp(-z))
    a = exp(z)
    return a/(1+a)


def solve(h, b):
    # Newton's system is positive definite with the nonzero slope penalty.
    for i, row in enumerate(h):
        check(row[i] > 0)
        for k in range(i+1, len(b)):
            factor = h[k][i]/row[i]
            b[k] -= factor*b[i]
            for j in range(i+1, len(b)):
                h[k][j] -= factor*row[j]
    for i in reversed(range(len(b))):
        b[i] = (b[i]-fsum(h[i][j]*b[j] for j in range(i+1,len(b))))/h[i][i]
    return b


def dot(a,b):
    return fsum(x*y for x,y in zip(a,b,strict=True))


def scaled(x, mu, sd):
    return [1.] + [(v-a)/d for v,a,d in zip(x,mu,sd,strict=True)]


def fit(rows, y):
    check(len(rows) == len(y) and set(y) == {0,1})
    mu = [fmean(col) for col in zip(*rows,strict=True)]
    sd = [sqrt(fmean((v-a)**2 for v in col)) or 1 for a,col in zip(mu,zip(*rows))]
    x = [scaled(row,mu,sd) for row in rows]
    n = len(mu)+1
    w = [0.]*n
    for _ in range(40):
        h = [[0.]*n for _ in w]
        gradient = [0.]+[10*v for v in w[1:]]
        for i in range(1,n):
            h[i][i] = 10.
        for row, label in zip(x,y):
            p = logit(dot(w,row))
            for i, v in enumerate(row):
                gradient[i] += (p-label)*v
                factor = p*(1-p)*v
                for j in range(i+1):
                    h[i][j] += factor*row[j]
        if max(map(abs,gradient)) < 1e-7:
            return dict(mean=mu,sd=sd,coef=w,gradient=max(map(abs,gradient)))
        for i in range(n):
            for j in range(i):
                h[j][i] = h[i][j]
        w = [a-b for a,b in zip(w,solve(h,gradient))]
    raise ArithmeticError('Не достигнута сходимость')


def forecast(item, weights):
    ps = {m:[] for m in (*METHODS,'personal','similar')}
    for x in features(item):
        for m in ps:
            if m in METHODS:
                w = weights[m]
                ps[m].append(logit(dot(w['coef'],scaled(x[m],w['mean'],w['sd']))))
            else:
                ps[m].append(x[m])
    return dict(key=sha(encode(item)), probabilities=ps)


def train(folder, receipt):
    stamp = read(folder/'receipt', receipt)
    check(stamp['protocol'] == protocol())
    x, y = read(folder/'training',stamp['training'])
    check(len(x) == 100 and all(sha(encode(a)) == b['key'] and len(b['y'])==44
                                for a,b in zip(x,y,strict=True)))
    rows = [v for item in x for v in features(item)]
    labels = [v for r in y for v in r['y']]
    return {m:fit([r[m] for r in rows], labels) for m in METHODS}


def calculate(folder, receipt, weights):
    stamp = read(folder/'receipt',receipt)
    check(stamp['protocol'] == protocol())
    items = read(folder/'inputs', stamp['visible'])
    check(len(items)==102)
    return dict(receipt=receipt, weights=weights, forecasts=[forecast(x,weights) for x in items])


def compare(groups):
    rng = Random(74601)
    blocks = [groups[k] for k in GROUPS]
    values = blocks[0]+blocks[1]
    n = len(values)
    boot = sorted((sum(rng.choices(blocks[0], k=len(blocks[0])))+
                   sum(rng.choices(blocks[1], k=len(blocks[1]))))/n for _ in range(5000))
    return dict(delta=fmean(values), interval=[boot[125],boot[4874]],
                leave_max=(fsum(values)-min(values))/(n-1))


def summarize(items, outcomes, forecasts):
    results, confusion = [], {k:[[0,0],[0,0]] for k in (*METHODS,'personal','similar')}
    for x, label, forecast_row in zip(items,outcomes,forecasts,strict=True):
        check(sha(encode(x)) == label['key'] == forecast_row['key'])
        y = label['y']
        check(len(y)==44 and set(y) <= {0,1})
        ps = forecast_row['probabilities']
        check(set(ps) == set(confusion))
        losses, avg = {}, {}
        for method, probs in ps.items():
            check(len(probs)==44 and all(isfinite(p) and 0<=p<=1 for p in probs))
            losses[method] = fmean((p-v)**2 for p,v in zip(probs,y))
            avg[method] = fmean(probs)
            for p,v in zip(probs,y):
                confusion[method][v][int(p>=.5)] += 1
        results.append(dict(group=x['group'], before=fmean(a[4] for a in x['history']),
                            observed=fmean(y), predicted=avg, losses=losses))
    def stats(sub):
        before = fmean(r['before'] for r in sub)
        after = fmean(r['observed'] for r in sub)
        return dict(people=len(sub), choices=44*len(sub), before=before, observed=after,
                    observed_shift=after-before,
                    predicted_shift={k:fmean(r['predicted'][k] for r in sub)-before for k in confusion},
                    brier={k:fmean(r['losses'][k] for r in sub) for k in confusion})
    groups = {g:[r for r in results if r['group']==g] for g in GROUPS}
    contrasts = {m:compare({g:[r['losses']['full']-r['losses'][m] for r in groups[g]]
                            for g in GROUPS}) for m in confusion if m != 'full'}
    main = contrasts['personal']
    return dict(overall=stats(results),by_group={k:stats(sub) for k,sub in groups.items()},
                comparisons=contrasts,confusion=confusion,primary='personal',
                advantage=main['interval'][1]<0 and main['leave_max']<0)


def score(root, receipt, forecast_key):
    folder = root/'blind'
    stamp = read(folder/'receipt',receipt)
    locked = read(folder/'forecast',forecast_key)
    check(locked == calculate(folder,receipt,train(folder,receipt)))
    inputs = read(folder/'inputs', stamp['visible'])
    outcomes = read(root/'outcomes', stamp['hidden'])
    return dict(**summarize(inputs,outcomes,locked['forecasts']), receipt=receipt,
                forecast=forecast_key, protocol=protocol(), credit=CREDIT,
                weights=locked['weights'],training=dict(people=100,choices=4400))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare','predict','score'))
    parser.add_argument('folder',type=Path)
    parser.add_argument('--receipt')
    parser.add_argument('--forecast')
    args = parser.parse_args()
    root = args.folder
    if args.stage == 'prepare':
        print(prepare(root))
    elif args.stage == 'predict':
        print(save(root/'forecast',calculate(root,args.receipt,train(root,args.receipt))))
    else:
        print(save(root/'score.json',score(root,args.receipt,args.forecast)))
