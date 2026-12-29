"""One out-of-study comparison of feasible action forecasts, without model selection."""
import argparse
from collections import Counter, defaultdict
from math import exp, fsum, log
from pathlib import Path
from struct import Struct
from zipfile import ZipFile

from tools import studio_goods as goods, studio_pool as pool
from tools.studio_goods_inputs import DOCS, change, check, read, save, sha

PLAN = '6a67e264054b74ccf42f53b58181c9fcf1a598226082dbdb011a991aba0e5018'
DATA = '93e83f4aeceba754bb7237ce6e64ffcd8613045f5d52b2278e25985d3af79be8'
ROW = Struct('<b15d3b4fd')


def version():
    check(sha((DOCS / 'leaders-plan.md').read_bytes()) == PLAN)
    return dict(plan=PLAN, data=DATA, source=goods.version(), code=sha(Path(__file__).read_bytes()))


def dataset(folder):
    # Mendeley may repack the zip. Pin the exact member, never execute archive code.
    with ZipFile(folder / 'original.zip') as archive:
        entry, = [f for f in archive.infolist() if f.filename.endswith('/result1/result1_data.dta')]
        check(entry.file_size < 2_000_000)
        raw = archive.read(entry)
    check(sha(raw) == DATA)
    records = raw.split(b'<data>', 1)[1].split(b'</data>', 1)[0]
    check(len(records) == ROW.size * 2560)
    players, sessions = defaultdict(dict), {}
    tables = defaultdict(list)
    for row in ROW.iter_unpack(records):
        period, own, total, condition, matching, session, pid, table = (
            int(row[j]) for j in (0, 2, 3, 13, 16, 19, 20, 21))
        check(1 <= period <= 10 and period not in players[pid])
        check(0 <= own <= 20 and 0 <= total-own <= 60)
        check(row[2] == own and row[3] == total)
        design = (session, condition, matching)
        check(sessions.setdefault(pid, design) == design)
        players[pid][period] = [own, total]
        tables[table].append((session, period, pid, own, total))
    check(len(players) == 256 and len(tables) == 640)
    check(Counter(s[0] for s in sessions.values()) == {i: 16 for i in range(1, 17)})
    check(Counter(s[1:] for s in sessions.values()) ==
          {(c, m): 32 for c in range(1, 5) for m in (0, 1)})
    for group in tables.values():
        check(len(group) == 4 and len({r[:2] for r in group}) == 1)
        check(all(r[4] == sum(t[3] for t in group) for r in group))
    x, labels = [], []
    for pid, rounds in sorted(players.items()):
        check(len(rounds) == 10)
        session, condition, matching = sessions[pid]
        x.append([rounds[i] for i in range(1, 7)])
        labels.append(dict(y=change(rounds[6][0], rounds[7][0]), group=session,
                           condition=condition, matching=matching))
    return x, labels


def prepare(folder):
    x, labels = dataset(folder)
    return save(folder / 'receipt', dict(version=version(), inputs=save(folder / 'inputs', x),
                                        targets=save(folder / 'targets', labels)))


def features(past, social):
    check(len(past) == 6 and all(0 <= a <= 20 and 0 <= b-a <= 60 for a,b in past))
    own = [a / 20 for a, _ in past]
    m = [(b-a) / 60 for a,b in past]
    levels = [change(a, b) for a, b in zip(own, own[1:])]
    x = own[-1]
    step = x-own[-2]
    v = [1., x, float(x == 0), float(x == 1), fsum(own)/6, step,
         *(levels.count(i)/5 for i in range(3)), abs(step)]
    if social:
        gap = x-m[-1]
        v.extend([m[-1], fsum(m)/6, m[-1]-m[-2], gap, abs(gap)])
    return v, [x > 0, True, x < 1]


def masked(p, allowed):
    check(len(p) == len(allowed) == 3)
    return pool.distribution([v if ok else 0. for v, ok in zip(p, allowed)])


def probabilities(beta, x, allowed):
    scores = [fsum(a*b for a, b in zip(row, x, strict=True)) for row in beta]
    peak = max(s for s, ok in zip(scores, allowed) if ok)
    return pool.distribution([exp(s-peak) if ok else 0. for s, ok in zip(scores, allowed)])


def fit(inputs, ys, social):
    """Damped Newton iterations. L2 keeps the full three-class parameterization identifiable."""
    samples = [features(v, social) for v in inputs]
    check(len(samples) == len(ys) > 0 and all(s[1][pool.index(y, 3)] for s,y in zip(samples, ys)))
    n = len(samples[0][0])
    penalty = ([.01] + [1.]*(n-1))*3
    flat = [0.]*(3*n)

    def rows(b):
        return [b[i:i+n] for i in range(0, 3*n, n)]

    def loss(b):
        weights = rows(b)
        return (fsum(p*w*w for p,w in zip(penalty, b)) -
                fsum(log(probabilities(weights, x, mask)[y]) for (x,mask),y in zip(samples,ys)))

    for _ in range(40):
        beta = rows(flat)
        grad = [2*p*w for p,w in zip(penalty, flat)]
        hessian = [[0.] * (3*n) for _ in flat]
        for j, p in enumerate(penalty):
            hessian[j][j] = 2*p
        for (x, mask), y in zip(samples, ys):
            pr = probabilities(beta, x, mask)
            for a, pa in enumerate(pr):
                if pa == 0:
                    continue
                for i, xi in enumerate(x, a*n):
                    grad[i] += xi*(pa-(y == a))
                    h = hessian[i]
                    for b, pb in enumerate(pr):
                        c = xi*pa*((a == b)-pb)
                        for j, xj in enumerate(x, b*n):
                            h[j] += c*xj
        if max(map(abs,grad)) < 1e-8:
            return beta
        direction = pool.solve(hessian, grad)
        initial = loss(flat)
        scale = 1.
        while scale > 1e-8:
            trial = [v-scale*d for v,d in zip(flat, direction)]
            if loss(trial) <= initial + 1e-12:
                flat = trial
                break
            scale /= 2
        else:
            raise ValueError('Line search failed')
    raise ValueError('Unconverged coefficients')


def train(d):
    rec = read(d / 'receipt', goods.RECEIPT)
    check(rec['version'] == goods.source.version())
    past = read(d / 'inputs', rec['inputs'])
    rows = read(d / 'train', rec['train'])
    check(len(rows) == 432 and {r['group'] for r in rows} == set(range(8)))
    samples = [past[r['i']] for r in rows]
    y = [r['y'] for r in rows]
    short = [[[own, own+sum(others)] for own, others, _ in p] for p in samples]
    coefficients = {key:fit(short, y, key == 'social') for key in ('social', 'own')}
    # This arm excludes the Qwen column by construction.
    ref = [(goods.encode_history(p, 0), v) for p,v in zip(samples, y)]
    oof = pool.oof(ref, [r['group'] for r in rows], 3)
    weights = pool.weights(oof, y, pool.ARMS['without_qwen'])
    return coefficients, ref, weights


def forecast(d, folder, key):
    rec = read(folder / 'receipt', key)
    check(rec['version'] == version())
    inputs = read(folder / 'inputs', rec['inputs'])
    check(len(inputs) == 256)
    coef, ref, weights = train(d)
    queries = [goods.encode_history(p, 0, external=True) for p in inputs]
    experts = pool.experts(ref, queries, 3)
    old = [pool.blend(e, weights) for e in experts]
    pred = dict(without_qwen=old, personal=[e['personal'] for e in experts],
                stay=[[0.,1.,0.]]*len(inputs),
                masked=[masked(p, features(v, False)[1]) for p,v in zip(old, inputs)])
    for name, beta in coef.items():
        pred[name] = [probabilities(beta, *features(r, name == 'social')) for r in inputs]
    return dict(version=version(), receipt=key, predictions=pred, coefficients=coef, weights=weights)


def assess(d, folder, key):
    obj = read(folder / 'forecast', key)
    check(obj == forecast(d, folder, obj['receipt']))
    rec = read(folder / 'receipt', obj['receipt'])
    x, labels = dataset(folder)
    check(x == read(folder / 'inputs', rec['inputs']) and labels == read(folder / 'targets',rec['targets']))
    pred = obj['predictions']
    result, _ = goods.evaluate(pred, labels, 'social', 'without_qwen')
    masks = defaultdict(list)
    for i, row in enumerate(labels):
        masks['random' if row['matching'] else 'fixed'].append(i)
        masks['simultaneous' if row['condition'] == 1 else 'leader'].append(i)
        masks['edge' if x[i][-1][0] in (0,20) else 'interior'].append(i)
    result.update(version=version(), forecast=key, receipt=obj['receipt'],
                  segments=goods.segments(pred, labels, masks),
                  credit='Chen, Liu, Zhang & Zheng (2026). doi:10.17632/jcjtsc8fcg.1. CC BY 4.0. New forecasts by PsyForge.')
    return save(folder / 'leaders.json', result)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare',action='store_true')
    group.add_argument('--receipt')
    group.add_argument('--forecast')
    a = p.parse_args()
    if a.prepare:
        print(prepare(a.folder))
    elif a.receipt:
        print(save(a.folder / 'forecast', forecast(a.source, a.folder, a.receipt)))
    else:
        print(assess(a.source, a.folder, a.forecast))
