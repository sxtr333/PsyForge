"""Custodian-only sensitivity to independent combinations of disputed actions."""
import argparse
from collections import Counter
from math import fsum, isclose
from pathlib import Path

from tools import studio_memory_control as memory
from tools.studio_holdout import ACTIONS, digest, read, require, sha, write, documents

PLAN = memory.PROTOCOL.with_name('disagreement-plan.md')
EXPECTED = '00f44b83e0fa6f51af8de04d97d09c4dcb0c43d3fe9ac634c180050187173036'
EPS = 1e-12


def version():
    require(sha(PLAN.read_bytes()) == EXPECTED)
    return dict(plan=EXPECTED, program=sha(Path(__file__).read_bytes()))


def agreement(a, b):
    require(set(a) == set(b) and a)
    n = len(a)
    matches = sum(a[k] == b[k] for k in a)
    ca, cb = Counter(a.values()), Counter(b.values())
    expected = sum(ca[label]*cb[label] for label in ca)
    denom = n*n - expected
    return dict(n=n, disagreements=n-matches, agreement=matches/n,
                kappa=(n*matches-expected)/denom if denom else None)


def limits(pred, ref, labels, spec):
    resolved, _ = memory.h.basic.check_labels(labels, pred)
    require(set(ref) == set(pred))
    low, high, gains = {}, {}, []
    for k in sorted(pred):
        # The squared indicator term cancels between model and reference.
        p, q = pred[k], ref[k]
        constant = fsum(x*x-y*y for x,y in zip(p,q,strict=True))
        def delta(label):
            i = ACTIONS.index(label)
            return constant - 2*(p[i]-q[i])
        alternatives = {resolved[k], labels['first']['actions'][k], labels['second']['actions'][k]}
        ordered = sorted(alternatives, key=lambda a: (delta(a), ACTIONS.index(a)))
        low[k], high[k] = ordered[0], ordered[-1]
        gains.append(delta(high[k]) - delta(resolved[k]))

    def stats(outcomes):
        result = memory.compare(pred, ref, outcomes, spec)
        return {k:result[k] for k in ('delta','interval','leave_one_out_max')}

    result = stats(resolved)
    n = len(pred)
    total = result['delta']*n
    minimum = 0 if total >= -EPS*n else None
    if minimum is None:
        for i, gain in enumerate(sorted(gains, reverse=True), 1):
            total += gain
            if total >= -EPS*n:
                minimum = i
                break
    return dict(resolved=result, low=stats(low), high=stats(high), changes_to_lose_mean=minimum)


def score(data, labels, docs, design, nonce, checksum, plan, registration, record, key, proof, memory_key):
    stamp = version()
    checked = memory.score(data, labels, docs, design, nonce, checksum, plan, registration,
                           record, key, proof, memory_key)
    spec = plan['model_plan']
    f = record['forecast']
    primary = f['results'][spec['primary']] if design['mode'] == 'panel' else f['predictions']
    pred = {k:memory.mix(f['base'], [int(i == v) for i in range(len(ACTIONS))])
            for k,v in primary.items()}
    refs = dict(base=dict.fromkeys(pred, f['base']), **memory.controls(data))
    bounds = {name:limits(pred, ref, labels, spec) for name,ref in refs.items()}
    for name, previous in checked['comparisons']['resolved'].items():
        require(isclose(bounds[name]['resolved']['delta'], previous['delta'], abs_tol=EPS))
    return dict(**stamp, assessment=checked['assessment'], memory_score=digest(checked),
                provenance_verified=False, raters=agreement(labels['first']['actions'],
                                                            labels['second']['actions']),
                comparisons=bounds)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    for name in ('receipt','registration','key','memory','version'):
        parser.add_argument('--'+name, required=True)
    args = parser.parse_args()
    require(digest(version()) == args.version, 'Версия программы или плана изменилась')
    root = args.folder
    def load(name):
        return read(root / (name+'.json'))
    result = score(load('input'), load('labels'), documents(root), load('design'),
                   load('private')['nonce'], args.receipt, load('plan'), args.registration,
                   load('forecast'), args.key, load('memory-lock'), args.memory)
    return write(root/'disagreement.json', result)


if __name__ == '__main__':
    print(main())
