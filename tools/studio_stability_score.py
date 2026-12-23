"""Offline agreement and coverage, checked against input hashes."""
from collections import Counter

from tools.studio_label_stability import (
    CASES, CODES, MODES, MODEL, decode, encode, inputs, manifest, request, require, sha,
)

SKIP = CODES[-1]


def stability(pairs):
    rated = [(x, y) for x, y in pairs if SKIP not in (x, y)]
    same = sum(x == y for x, y in rated)
    double = pairs.count((SKIP, SKIP))
    return dict(total=len(pairs), both_rated=len(rated), agree_rated=same,
                rate=same / len(rated) if rated else None,
                switched=len(rated) - same, agree_all=same + double,
                double_abstain=double, single_abstain=len(pairs) - double - len(rated))


def summary(rows):
    by_mode = {}
    for mode in MODES:
        counts = Counter(mark[mode] for mark, _ in rows)
        by_mode[mode] = dict(counts=dict(counts), abstain=counts[SKIP],
                             rated=len(rows) - counts[SKIP],
                             agree_original=sum(mark[mode] == orig for mark, orig in rows))
    paired = Counter()
    for mark, orig in rows:
        a, c = mark['A'], mark['C']
        if SKIP not in (a, c):
            paired[{(True, True): 'both', (True, False): 'only_a',
                    (False, True): 'only_c', (False, False): 'neither'}[a == orig, c == orig]] += 1
    return dict(n=len(rows), modes=by_mode,
                order={k: stability([(m[k], m[k+'r']) for m, _ in rows]) for k in ('A', 'C')},
                vs_original={k: paired[k] for k in ('both', 'only_a', 'only_c', 'neither')})


def evaluate(data, key):
    require(sha(encode(data)) == key)
    identity = data['identity']
    require(all(identity[k] == v for k, v in manifest().items()))
    runtime = identity['runtime']
    require(runtime['model'] == MODEL and runtime['codes'] == list(CODES)
            and runtime['source'] == identity['sources']['studio_final_turn.py'])
    require(set(data['answers']) == {str(seed) for _, seed in CASES})
    totals = []
    results = {}
    for seed, (views, labels) in inputs():
        entries = data['answers'][seed]
        require(set(entries) == set(views) == set(labels))
        rows = []
        for draw, entry in entries.items():
            require(set(entry) == set(MODES) and labels[draw] in CODES[:-1])
            marks = {}
            for mode, value in entry.items():
                require(set(value) == {'prompt', 'raw', 'mark'})
                require(value['prompt'] == sha(encode(request(mode, views[draw]))))
                marks[mode] = decode(mode, value['raw'])
                require(marks[mode] == value['mark'])
            rows.append((marks, labels[draw]))
        results[seed] = summary(rows)
        totals.extend(rows)
    return dict(blind=key, expert=False, results=results, pooled=summary(totals))
