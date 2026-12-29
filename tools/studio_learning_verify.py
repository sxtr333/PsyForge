"""Offline, independent replay of the December game experiments.

No Studio imports. The archived Qwen probabilities and fitted weights are inputs.
Verify the training objective's gradient without repeating the parameter search.
Print aggregates only. Usage: python3 -m tools.studio_learning_verify [D1 D2]
"""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from math import exp, fsum, isclose
from pathlib import Path
from random import Random
from statistics import fmean, pstdev

CORE = 'c7b0ce7d328d7c510b37979af132ea8c3b083add84d08639cc36949c579aecba'
WEIGHTS = '044f84026d91fcf8c87fefd807545b520dac121a0a0daa1f39fe176a7bf10461'
RECEIPTS = ('ecb5a6b2dd9fffdbb81538f15ebb338c88c84c2427ae00d750f25b3f11434b41',
            '9e479407d4f9abb67066ae417023e341b57e6a0a0ea0f9804376ca0eab29f887')
FORECASTS = ('5ef028d06d282af20ab501f3543a49c93ae86ee90020a006f4545ae2e96969b4',
             '1baed5fb4676e4b3f92156a23f0991242d5b6c4e4a8bacf15ffeadf290c72aa7')


def require(ok):
    if not ok:
        raise ValueError('Archive verification failed')


def load(path, digest=None):
    raw = path.read_bytes()
    if digest:
        require(hashlib.sha256(raw).hexdigest() == digest)
    return json.loads(raw)


def token(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def compare(left, right):
    """Only tolerate differences from floating-point summation order."""
    if isinstance(left, dict):
        require(isinstance(right, dict) and left.keys() == right.keys())
        for k, v in left.items():
            compare(v, right[k])
    elif isinstance(left, list):
        require(isinstance(right, list) and len(left) == len(right))
        for a, b in zip(left, right):
            compare(a, b)
    elif type(left) in (int, float):
        require(type(right) in (int, float) and isclose(left, right, rel_tol=0, abs_tol=1e-12))
    else:
        require(left == right and type(left) is type(right))


def histories(path, external):
    """Return split, clusters and chronological plays from source columns only."""
    sequences = defaultdict(dict)
    membership = {}
    pairs = defaultdict(list)
    payments = {'AA': 5, 'AB': 1, 'BA': 7, 'BB': 2}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            if external:
                u, g, pair = row['participant.code'], row['session.code'], row['group.id']
                n = int(row['subsession.round_number'])
                a, b = row['player.choice'], row['player.other_choice']
                require(a+b in payments and float(row['player.payoff_game']) == payments[a+b])
                pairs[pair, n].append((g, a, b))
                play = [10/3, 40/3, 'C' if a == 'A' else 'D', 'C' if b == 'A' else 'D']
            else:
                u, g, pair = row['User_ID'], int(row['Experiment_number']), None
                n = int(row['Round_number'])
                play = [int(row['S']), int(row['T']), row['Action'], row['Opponent_Action']]
            require(membership.setdefault(u, (g, pair)) == (g, pair) and n not in sequences[u])
            sequences[u][n] = play
    for sides in pairs.values():
        require(len(sides) == 2)
        (g, a, b), reverse = sides
        require(reverse == (g, b, a))
    groups = sorted({g for g, _ in membership.values()})
    train = set() if external else set(groups[:15])
    require(len(groups) == (12 if external else 45))
    require(len(sequences) == (228 if external else 541))
    if external:
        require(len(pairs) == 1140 and all(len(seq) == 10 for seq in sequences.values()))
    ordered = []
    for u, rounds in sequences.items():
        g, pair = membership[u]
        prefix = [rounds.get(i) for i in range(1, 11)]
        if all(p and p[2] in ('C', 'D') and p[3] in ('C', 'D') for p in prefix):
            ordered.append((g in train, g, pair, prefix))
    return sorted(ordered, key=lambda r: not r[0])


def vector(history, s, t, q):
    """Independent expression of the raw-scale model coordinates."""
    n = len(history)
    a = [x[2] == 'C' for x in history]
    b = [x[3] == 'C' for x in history]
    p, r = sum(a)/n, sum(b)/n
    u, v = s/5-1, 2-t/5
    def matched(which, cutoff, sign):
        similar = [x[2] == 'C' for x in history if (sign*(x[which]-cutoff) > 0) ==
                   (sign*((s, t)[which]-cutoff) > 0)]
        return (sum(similar)+2*p)/(2+len(similar))
    return dict(length=n, s=u, t=v, safe=s > 5, attractive=t < 10, both=u*v,
                personal=p, partner=r, qwen=q, last=a[-1], other_last=b[-1],
                recent=fmean(a[-3:]), other_recent=fmean(b[-3:]),
                mutual=sum(x[2:] == ['C','C'] for x in history)/n,
                prev_s=fmean(x[0] for x in history)/5-1,
                prev_t=2-fmean(x[1] for x in history)/5,
                own_s=u*p, own_t=v*p, other_s=u*r, other_t=v*r,
                similar_s=matched(0, 5, 1), similar_t=matched(1, 10, -1))


def probability(model, x):
    z = fsum([model['intercept'], *(x[k]*w for k, w in model['weights'].items())])
    return 1/(1+exp(-z))


def verify_fit(model, cases):
    # Derivative of summed log loss plus lambda/2 * ||standardized beta||^2.
    require(model['samples'] == len(cases))
    residual = [probability(model, x)-y for x, y in cases]
    gradient = [fsum(residual)]
    for k, w in model['weights'].items():
        col = [x[k] for x, _ in cases]
        center, scale = fmean(col), pstdev(col) or 1
        gradient.append(fsum(d*(v-center)/scale for d, v in zip(residual, col))
                        + model['penalty']*w*scale)
    require(max(map(abs, gradient)) < 1e-4)


def matrix(p, y):
    """Rows actual D/C, columns forecast D/C. Exactly 50% counts as C."""
    m = [[0, 0], [0, 0]]
    for estimate, observed in zip(p, y, strict=True):
        require(0 <= estimate <= 1 and observed in (0, 1))
        m[observed][estimate >= .5] += 1
    return m


def uncertainty(deltas, clusters):
    blocks = defaultdict(list)
    for d, cluster in zip(deltas, clusters, strict=True):
        blocks[cluster].append(d)
    n = len(blocks)
    require(n > 1)
    by_group = [(fsum(values), len(values)) for _, values in sorted(blocks.items())]
    rng = Random(73046)
    def sample():
        totals, sizes = zip(*(by_group[int(rng.random()*n)] for _ in range(n)))
        return fsum(totals) / sum(sizes)
    series = sorted(sample() for _ in range(5000))
    leave = [fmean(v for v, group in zip(deltas, clusters) if group != held) for held in blocks]
    return dict(groups=n, delta=fmean(deltas), interval=[series[125], series[4874]],
                leave_one_out=[min(leave), max(leave)])


def summarize(p, y, groups):
    m = {k: matrix(v, y) for k, v in p.items()}
    loss = {k: [(a-b)**2 for a, b in zip(v, y)] for k, v in p.items()}
    changed = [int(a != b) for a, b in zip(y, p['last'])]
    def subsample(indices):
        if len(indices) < 10:
            return None
        return dict(n=len(indices), predicted=fmean(p['learned'][i] for i in indices),
                    observed=fmean(y[i] for i in indices),
                    brier={k: fmean(err[i] for i in indices) for k, err in loss.items()})
    models, comparisons = {}, {}
    for k, probabilities in p.items():
        flips = [abs(a-b) for a, b in zip(probabilities, p['last'])]
        models[k] = dict(predicted=fmean(probabilities), brier=fmean(loss[k]),
                         accuracy=(m[k][0][0]+m[k][1][1])/len(y), change_rate=fmean(flips),
                         change_brier=fmean((a-b)**2 for a, b in zip(flips, changed)))
        if k != 'learned':
            diff = [a-b for a, b in zip(loss['learned'], loss[k])]
            comparisons[k] = {g: uncertainty(diff, ids) for g, ids in groups.items()}
    bins = [subsample([i for i, value in enumerate(p['learned'])
                       if j/5 <= value and (j == 4 or value < (j+1)/5)]) for j in range(5)]
    summary = dict(n=len(y), observed=fmean(y), models=models, calibration=bins,
                   change_rate=fmean(changed), primary='personal', comparisons=comparisons,
                   stable=subsample([i for i, c in enumerate(changed) if not c]),
                   changed=subsample([i for i, c in enumerate(changed) if c]),
                   advantage=all(max(v['interval']+v['leave_one_out']) < 0
                                 for v in comparisons['personal'].values()))
    return summary, m


def replay(root, external):
    blind = root/'blind'
    receipt = load(blind/'receipt', RECEIPTS[external])
    source = root/('DB.csv' if external else 'decisions.csv')
    require(hashlib.sha256(source.read_bytes()).hexdigest() == receipt.get('protocol', receipt)['source'])
    records = histories(source, external)
    count = sum(r[0] for r in records)
    require((count, len(records)-count) == ((0, 228) if external else (159, 358)))
    inputs = load(blind/'inputs', receipt['inputs'])
    labels = load(root/'outcomes', receipt['labels' if external else 'outcomes'])
    sealed = load((blind if external else root)/'predictions', FORECASTS[external])
    fit = load((blind if external else root)/'model', CORE)
    predictions = sealed['results']
    require(sealed['receipt'] == RECEIPTS[external] and len(records) == len(inputs))
    require(len(predictions) == len(labels) == len(records)-count)
    if not external:
        weights = load(root/'weights', WEIGHTS)
        require(sealed['model'] == WEIGHTS and weights['initial'] == CORE)
        compare(fit, {k: weights[k] for k in fit})
        train = load(root/'training', receipt['training'])
        qwen = load(blind/'qwen', weights['qwen'])
        require(len(train) == count and len(qwen['predictions']) == len(inputs))
        require(qwen['receipt'] == RECEIPTS[0])
    cases, calibration, y = [], [], []
    groups, forecasts = defaultdict(list), defaultdict(list)
    for i, (development, g, pair, rounds) in enumerate(records):
        s, t, a, _ = rounds[-1]
        item = dict(S=s, T=t, history=rounds[:-1])
        require(item == inputs[i])
        key, outcome = token(item), int(a == 'C')
        q = None
        if not external:
            row = qwen['predictions'][i]
            require(row['key'] == key and 0 <= row['p'] <= 1)
            q = row['p']
        x = vector(rounds[:-1], s, t, q)
        if development:
            require(train[i] == dict(item=item, y=outcome, session=g))
            calibration.append((x, outcome))
            for j in range(1, 10):
                cases.append((vector(rounds[:j], *rounds[j][:2], None), int(rounds[j][2] == 'C')))
            continue
        label, pred = labels[i-count], predictions[i-count]
        require(label['session'] == g and label['key'] == key == pred['key'] and label['y'] == outcome)
        y.append(outcome)
        groups['session'].append(g)
        values = {k: probability(fit[k], x) for k in ('learned', 'situation')}
        values.update(personal=x['personal'], last=int(x['last']))
        if external:
            require(label['pair'] == pair)
            groups['pair'].append(pair)
            values['half'] = .5
        else:
            require(label['test'] is True)
            values.update(qwen=q, calibrated=probability(weights['calibrated'], x))
        compare(values, pred['p'])
        for name, value in values.items():
            forecasts[name].append(value)
    if not external:
        for k in ('learned', 'situation'):
            verify_fit(fit[k], cases)
        verify_fit(weights['calibrated'], calibration)
    calculated, matrices = summarize(forecasts, y, groups)
    saved = load(root/'score.json')
    require(saved['forecast'] == FORECASTS[external] and saved['receipt'] == RECEIPTS[external])
    compare(calculated, {k: saved[k] for k in calculated})
    return dict(n=len(y), groups={k: len(set(g)) for k, g in groups.items()},
                confusion=matrices, credit=saved['credit'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path, default=Path('runs/studio/learning-01'))
    parser.add_argument('transfer', nargs='?', type=Path, default=Path('runs/studio/learning-external'))
    args = parser.parse_args()
    print(json.dumps(dict(rows='observed D,C', columns='predicted D,C', threshold=.5,
                          source=replay(args.source, False), transfer=replay(args.transfer, True))))
