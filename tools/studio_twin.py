"""Reproducible, offline wave-split analysis of Twin-2K-500. No row exports."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from random import Random
from statistics import fmean

DOCS = Path(__file__).resolve().parents[1] / 'docs/studio/v7'
FILES = {
    'question_catalog.json': 'e72e305f0c7c83bb990e97de4c0cf2c718ead18cc197239b7feeb354c9ac1bef',
    'wave1_3_response_label.csv': '4d735be9e5f00d072d17be25029cef524de9ec383911a4acc44f0b64a9c5818c',
    'wave4_response_label.csv': '02eb7eeff000406ff70c954565dada7a4a8d997c2f8152aec8d32a1e719e3681',
}
PLAN = '1e019ed792766e99eee0ec5a5fa67771d17ea0b586fc9fcea7d36205a852cb21'
ITEMS = ('QID161', 'QID162')
MODELS = ('group', 'repeat', 'memory', 'emotion', 'shuffled')


def check(ok):
    if not ok:
        raise ValueError('Input or protocol mismatch')


def digest(raw):
    return sha256(raw).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def parts(ids):
    check(len(ids) == len(set(ids)) == 2058)
    ordered = sorted(ids, key=lambda x: digest(('psyforge-twin-1:' + x).encode()))
    return ordered[:1029], ordered[1029:]


def read(path, q, earlier=None, allowed=None):
    """In prediction mode, do not decode, store or use test outcomes."""
    out, seen = {}, set()
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f)
        check(len(rows.fieldnames) == len(set(rows.fieldnames)))
        for row in rows:
            key = row['pid']
            check(key and key not in seen and None not in row)
            seen.add(key)
            present = [k for k in ITEMS if row[k]]
            check(len(present) == 1)
            item = present[0]
            if earlier is not None:
                check(key in earlier and earlier[key][0] == item)
                if key not in allowed:
                    continue
            opts = q[item]['Options']
            check(row[item] in opts)
            rating = opts.index(row[item]) + 1
            if earlier is None:
                columns = q['QID232']['Columns']
                values = tuple(columns.index(row[c]) + 1 for c in q['QID232']['csv_columns'])
                check(len(values) == 20)
                out[key] = (item, rating, values)
            else:
                out[key] = int(rating >= 5)
    if earlier is not None:
        check(seen == set(earlier) and set(out) == allowed)
    return out


def ridge(x, y):
    """Solve (X'X+100I)b=X'y via elimination on a positive definite system."""
    cols = list(zip(*x, strict=True))
    def dot(u, v):
        return fsum(a*b for a, b in zip(u, v, strict=True))
    matrix = [[dot(a, b) + 100*(i == j) for j, b in enumerate(cols)] + [dot(a, y)]
              for i, a in enumerate(cols)]
    for i, row in enumerate(matrix):
        check(row[i] > 0)
        row[:] = [v / row[i] for v in row]
        for j, other in enumerate(matrix):
            if i != j:
                other[:] = [a - other[i]*b for a, b in zip(other, row)]
    return [r[-1] for r in matrix]


def forecasts(early, train, test, y):
    check(set(y) == set(train) and not set(train).intersection(test) and
          len(early) == len(train) + len(test) == len(set(train+test)))
    groups, cells, donors = defaultdict(list), defaultdict(list), defaultdict(list)
    for k in train:
        groups[early[k][0]].append(k)
        cells[early[k][:2]].append(k)
    for k in test:
        donors[early[k][:2]].append(k)
    swap = {k: ids[(i+1) % len(ids)] for ids in donors.values() for i, k in enumerate(ids)}
    rates = {g: fmean(y[k] for k in ids) for g, ids in groups.items()}
    means, memory = {}, {}
    for g, level in set(v[:2] for v in early.values()):
        ids = cells[g, level]
        memory[g, level] = (sum(y[k] for k in ids) + 10*rates[g]) / (len(ids)+10)
        means[g, level] = list(map(fmean, zip(*(early[k][2] for k in (ids or groups[g])))))
    def centered(k):
        return [v-m for v, m in zip(early[k][2], means[early[k][:2]], strict=True)]
    beta = ridge([centered(k) for k in train], [y[k]-memory[early[k][:2]] for k in train])
    def adjusted(k):
        p = memory[early[k][:2]] + fsum(v*b for v, b in zip(centered(k), beta))
        return min(1., max(0., p))
    return [(rates[early[k][0]], int(early[k][1] >= 5), memory[early[k][:2]],
             adjusted(k), adjusted(swap[k])) for k in test], sum(k == v for k,v in swap.items())


def prepare(folder):
    check(digest((DOCS/'twin-plan.md').read_bytes()) == PLAN)
    for name, value in FILES.items():
        check(digest((folder/name).read_bytes()) == value)
    catalog, before, after = [folder/k for k in FILES]
    q = {d['QuestionID']:d for d in json.loads(catalog.read_bytes())}
    early = read(before, q)
    train, test = parts(early)
    y = read(after, q, early, set(train))
    pred, same = forecasts(early, train, test, y)
    receipt = dict(plan=PLAN, program=digest(Path(__file__).read_bytes()), files=FILES,
                   forecasts=digest(encode([test,pred])), training=len(train), test=len(test), unchanged=same)
    return receipt, pred, test, early, after, q


def contrast(delta, variants):
    n = len(delta)
    rng = Random(74528)
    averages = sorted(fsum(rng.choices(delta, k=n))/n for _ in range(10000))
    total = fsum(delta)
    loo = [(total-v)/(n-1) for v in delta]
    sub = {g:fmean(d for d,k in zip(delta,variants,strict=True) if k == g) for g in ITEMS}
    return dict(mean=total/n, interval=[averages[249],averages[9749]],
                leave_one_out=[min(loo),max(loo)], by_version=sub,
                improved=sum(x<0 for x in delta), worse=sum(x>0 for x in delta),
                equal=delta.count(0), passes=max(averages[9749],max(loo),*sub.values()) < 0)


def score(prepared, expected):
    receipt, pred, test, early, after, q = prepared
    check(digest(encode(receipt)) == expected)
    truth = read(after, q, early, set(test))
    variants = [early[k][0] for k in test]
    losses = {name:[(p[j]-truth[k])**2 for p,k in zip(pred,test,strict=True)]
              for j,name in enumerate(MODELS)}
    comparisons = {}
    for a,b in [('emotion','memory'),('memory','group'),('memory','repeat')]:
        comparisons[a+'-'+b] = contrast([v-w for v,w in zip(losses[a],losses[b])],variants)
    return dict(receipt=receipt, key=expected, sizes={g:variants.count(g) for g in ITEMS},
                positive=sum(truth.values()), brier={k:fmean(v) for k,v in losses.items()},
                comparisons=comparisons)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('--score')
    args = parser.parse_args()
    prepared = prepare(args.folder)
    if not args.score:
        print(digest(encode(prepared[0])))
    else:
        report = score(prepared,args.score)
        file = DOCS/'twin.json'
        if file.exists():
            check(file.read_bytes() == encode(report))
        else:
            with file.open('xb') as f:
                f.write(encode(report))
        print(json.dumps(report,indent=2))
