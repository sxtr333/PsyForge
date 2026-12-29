"""Matched last-round forecasts in published fixed-length games."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
from statistics import fmean

from psyforge.studio.choice_model import predict as game_predict
from tools.studio_learning_inputs import DOCS, read, check, encode, sha, save
from tools import studio_learning_score as scoring, studio_learning_verify as audit
from tools.studio_learning_transfer import FROZEN

PLAN = 'dd043d02bca3e139974733228a5cbeaadd666e78ccfbb03c01a5d5b707686559'
FILES = {'new': '1d7fa86961a9315f5816eb1265cf3e75fa3ded56538e9e44e49418b7062ebb1d',
         'meta': '617d89f8d7dda617b4024db7d7100eb2aacb6ea047aae8f7402add3e1a140bb2'}
CREDIT = ('Embrey, Fréchette and Yuksel, https://doi.org/10.7910/DVN/WCHA2J. '
          'Derived last-round forecasts. Dr Brain comparator: Poncela-Casasnovas et al., '
          'https://zenodo.org/records/1127154, CC BY-SA 4.0.')


def protocol():
    check(sha((DOCS/'fixed-plan.md').read_bytes()) == PLAN)
    return dict(plan=PLAN, files=FILES, initial=FROZEN,
                scripts={p.name:sha(p.read_bytes()) for p in map(Path, (
                    __file__, scoring.__file__, audit.__file__,
                    'psyforge/studio/choice_model.py'))})


def load_rows(root, name):
    raw = (root/(name+'.txt')).read_bytes()
    check(sha(raw) == FILES[name])
    start, periods = (21, {'4','8'}) if name == 'new' else (23, {'10'})
    return [r for r in csv.DictReader(raw.decode('latin1').splitlines()[start:], delimiter='\t')
            if r['horizon'] in periods and r['supergame'] == '1']


def split(rows):
    people = defaultdict(dict)
    info = {}
    for r in rows:
        uid, oid, n, length = r['id'], r['oid'], int(r['round']), int(r['horizon'])
        facts = (r.get('paper','training'), r['session'], oid, length,
                 tuple(float(r[k]) for k in 'rstp'))
        check(uid != oid and facts == info.setdefault(uid, facts))
        check(n not in people[uid] and 1 <= n <= length and r['coop'] in ('0','1'))
        people[uid][n] = int(r['coop'])
    inputs, labels = [], []
    for uid, history in people.items():
        paper, session, oid, length, values = info[uid]
        check(info.get(oid) == (paper, session, uid, length, values))
        check(len(history) == len(people[oid]) == length and length in (4,8,10))
        r, s, t, p = values
        check(t > r > p > s)
        item = dict(S=5+5*(s-p)/(r-p), T=5+5*(t-p)/(r-p),
                    moves=[2*history[i]+people[oid][i] for i in range(1,length)])
        inputs.append(item)
        labels.append(dict(y=history[length], paper=paper, session=session,
                           pair=sorted((uid,oid))[0], key=sha(encode(item))))
    return inputs, labels


def prepare(root):
    train, test = [load_rows(root, k) for k in ('new','meta')]
    check({r['id'] for r in train}.isdisjoint(r['id'] for r in test))
    a, b = split(train)
    x, y = split(test)
    check(len(a) == 212 and len(x) == 118 and len({r['paper'] for r in y}) == 3)
    check(len({r['session'] for r in b}) == 12 and len({r['session'] for r in y}) == 8)
    check(len({r['pair'] for r in y}) == 59)
    blind = root/'blind'
    blind.mkdir(mode=0o700)
    training = [[item['moves'], label['y']] for item, label in zip(a, b, strict=True)]
    manifest = dict(protocol=protocol(), training=save(blind/'training', training),
                    inputs=save(blind/'inputs', x), outcomes=save(root/'outcomes', y))
    return save(blind/'receipt', manifest)


def fit(rows):
    check(rows and all(len(h) in (3,7) and set(h) <= set(range(4)) and y in (0,1) for h,y in rows))
    def smooth(subset, prior, n):
        return (sum(subset)+prior*n)/(len(subset)+n)
    base = smooth([y for _,y in rows], .5, 2)
    own = [smooth([y for h,y in rows if h[-1]//2 == i], base, 4) for i in range(2)]
    pair = [smooth([y for h,y in rows if h[-1] == i], base, 4) for i in range(4)]
    matrix = [[smooth([y for h,y in rows if h[-2:] == [i,j]], pair[j], 8)
               for j in range(4)] for i in range(4)]
    return dict(base=base, own=own, pair=pair, matrix=matrix)


def estimate(item, weights, original):
    check(set(item) == {'S','T','moves'} and len(item['moves']) == 9)
    h, s, t = item['moves'], item['S'], item['T']
    check(all(type(i) is int and 0 <= i < 4 for i in h))
    i, j = h[-2:]
    x = dict(S=s, T=t, history=[[s,t,'DC'[a//2],'DC'[a%2]] for a in h])
    return dict(learned=weights['matrix'][i][j], base=weights['base'], own=weights['own'][j//2],
                pair=weights['pair'][j], last=j//2, personal=fmean(a//2 for a in h),
                original=game_predict(original,x))


def calculate(blind, key):
    manifest = read(blind/'receipt', key)
    check(manifest['protocol'] == protocol())
    training = read(blind/'training', manifest['training'])
    x = read(blind/'inputs', manifest['inputs'])
    check(len(training) == 212 and len(x) == 118)
    frozen = read(DOCS/'learning-model.json', '044f84026d91fcf8c87fefd807545b520dac121a0a0daa1f39fe176a7bf10461')
    core = {k:v for k,v in frozen.items() if k not in ('calibrated','initial','qwen')}
    check(sha(encode(core)) == FROZEN)
    weights = fit(training)
    forecasts = [dict(key=sha(encode(row)), p=estimate(row, weights, core['learned'])) for row in x]
    return dict(receipt=key, weights=weights, forecasts=forecasts)


def score(root, key, forecast):
    blind = root/'blind'
    record = read(blind/'predictions', forecast)
    check(record == calculate(blind,key))
    labels = read(root/'outcomes', read(blind/'receipt',key)['outcomes'])
    predictions = record['forecasts']
    check(all(r['key'] == p['key'] for r,p in zip(labels,predictions,strict=True)))
    ps, y = [r['p'] for r in predictions], [r['y'] for r in labels]
    groups = {k:[r[k] for r in labels] for k in ('session','pair')}
    report = scoring.evaluate(ps,y,groups)
    matrices = {k:audit.matrix([p[k] for p in ps],y) for k in ps[0]}
    papers = {}
    for paper in sorted({r['paper'] for r in labels}):
        idx = [i for i,r in enumerate(labels) if r['paper'] == paper]
        check(len(idx) >= 10)
        papers[paper] = dict(n=len(idx), observed=fmean(y[i] for i in idx),
            brier={k:fmean((ps[i][k]-y[i])**2 for i in idx) for k in ps[0]},
            delta_without=fmean((p['learned']-v)**2-(p['personal']-v)**2
                                for i,(p,v) in enumerate(zip(ps,y)) if i not in idx))
    report['advantage'] &= all(r['delta_without'] < 0 for r in papers.values())
    return dict(**report, papers=papers, confusion=matrices, forecast=forecast,
                receipt=key, protocol=protocol(), credit=CREDIT, weights=record['weights'])


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare','predict','score'])
    parser.add_argument('folder', type=Path)
    parser.add_argument('--receipt')
    parser.add_argument('--forecast')
    args = parser.parse_args()
    if args.stage == 'prepare':
        print(prepare(args.folder))
    elif args.stage == 'predict':
        print(save(args.folder/'predictions', calculate(args.folder,args.receipt)))
    else:
        print(save(args.folder/'score.json', score(args.folder,args.receipt,args.forecast)))
