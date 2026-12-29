"""Evaluate fixed probabilities, retaining clusters in paired comparisons."""
from collections import defaultdict
import argparse
from pathlib import Path
import random
from statistics import fmean
from tools.studio_learning import PLAN, CREDIT, scripts, src, probabilities
from tools.studio_cooperation import check, save, sha, encode
from tools.studio_learning_inputs import read


def interval(differences, blocks):
    totals = defaultdict(list)
    for d, g in zip(differences, blocks, strict=True):
        totals[g].append(d)
    groups = [(sum(totals[g]), len(totals[g])) for g in sorted(totals)]
    if len(groups) < 2:
        return None
    n, total = len(blocks), sum(differences)
    rng = random.Random(73046)
    boots = []
    for _ in range(5000):
        draw = rng.choices(groups, k=len(groups))
        boots.append(sum(s for s, _ in draw)/sum(k for _, k in draw))
    boots.sort()
    leave = [(total-s)/(n-k) for s, k in groups]
    return dict(groups=len(groups), delta=total/n, interval=[boots[125], boots[4874]],
                leave_one_out=[min(leave), max(leave)])


def evaluate(forecasts, targets, blocks):
    n = len(targets)
    names = list(forecasts[0])
    check(n == len(forecasts) and n >= 10 and set(targets) <= {0, 1})
    check(all(set(p) == set(names) and p['last'] in (0, 1) and
              all(type(v) in (int, float) and 0 <= v <= 1 for v in p.values()) for p in forecasts))
    changed = [int(y != p['last']) for y, p in zip(targets, forecasts)]
    errors = {k: [(p[k]-y)**2 for p, y in zip(forecasts, targets)] for k in names}
    def subgroup(indices):
        if len(indices) < 10:
            return None
        return dict(n=len(indices), predicted=fmean(forecasts[i]['learned'] for i in indices),
                    observed=fmean(targets[i] for i in indices),
                    brier={k: fmean(values[i] for i in indices) for k, values in errors.items()})
    comparisons = {}
    for k in names:
        if k == 'learned':
            continue
        diff = [a-b for a, b in zip(errors['learned'], errors[k])]
        comparisons[k] = {name: interval(diff, groups) for name, groups in blocks.items()}
    models = {}
    for k in names:
        switch = [1-p[k] if p['last'] else p[k] for p in forecasts]
        models[k] = dict(brier=fmean(errors[k]), predicted=fmean(p[k] for p in forecasts),
                         accuracy=fmean((p[k] >= .5) == y for p, y in zip(forecasts, targets)),
                         change_rate=fmean(switch), change_brier=fmean((p-y)**2 for p,y in zip(switch, changed)))
    bins = [subgroup([i for i, row in enumerate(forecasts) if min(4, int(row['learned']*5)) == j])
            for j in range(5)]
    return dict(n=n, observed=fmean(targets), change_rate=fmean(changed), models=models,
                changed=subgroup([i for i, v in enumerate(changed) if v]),
                stable=subgroup([i for i, v in enumerate(changed) if not v]),
                comparisons=comparisons, calibration=bins, primary='personal',
                advantage=all(r and r['interval'][1] < 0 and max(r['leave_one_out']) < 0
                              for r in comparisons['personal'].values()) and bool(blocks))


def score(root, key, forecast):
    manifest, inputs = src.verify(root/'blind', key)
    sealed = read(root/'predictions', forecast)
    weights = read(root/'weights', sealed['model'])
    check(sealed['receipt'] == weights['receipt'] == key and weights['plan'] == PLAN)
    check(weights['scripts'] == scripts())
    old = read(root/'model', weights['initial'])
    check(all(weights[k] == v for k, v in old.items()))
    qwen = read(root/'blind'/'qwen', weights['qwen'])
    check(qwen['receipt'] == key and qwen['settings']['model_digest'] == src.MODEL)
    train = read(root/'training', manifest['training'])
    labels = read(root/'outcomes', manifest['outcomes'])
    groups = [row['session'] for row in labels]
    check(len(labels) == 358 and len(set(groups)) == 30 and
          set(groups).isdisjoint(r['session'] for r in train))
    for item, row, p, q in zip(inputs[len(train):], labels, sealed['results'],
                               qwen['predictions'][len(train):], strict=True):
        check(row['key'] == p['key'] == q['key'] == sha(encode(item)) and row['test'])
        check(p['p'] == probabilities(weights, item, q['p']))
    summary = evaluate([r['p'] for r in sealed['results']], [r['y'] for r in labels], dict(session=groups))
    return dict(**summary, model=sealed['model'], receipt=key, forecast=forecast,
                counts=manifest['counts'], plan=PLAN, credit=CREDIT,
                scorer=sha(Path(__file__).read_bytes()), qwen=qwen['settings'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('receipt')
    parser.add_argument('forecast')
    args = parser.parse_args()
    result = score(args.directory, args.receipt, args.forecast)
    print(save(args.directory/'score.json', result))
