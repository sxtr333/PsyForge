"""Aggregate blinded ratings on the custodian's machine or replay the Sappelli benchmark."""
import argparse
from collections import Counter
import csv
from io import StringIO
import json
from pathlib import Path

from tools import studio_raters as raters
from tools.studio_disagreement import agreement
from tools.studio_holdout import ACTIONS, digest, read, require, sha, write

PLAN = 'a6f9da294158be97b5cb2746fdd72df6cee3a63c409d05b66abfaafd10d75088'
SOURCE = '2b90354a06295510ff69b6184fb9e4ea718b45257f18bf0b1499b17ee868a0b9'
CODES = ('amend', 'commit', 'deliver', 'greet', 'propose', 'refuse', 'remind', 'request')


def report(pairs, codes):
    codes = list(codes)
    a, b = {}, {}
    counts = Counter()
    require(len(set(codes)) == len(codes))
    for i, (x, y) in enumerate(pairs):
        require(x in codes and y in codes)
        a[i], b[i] = x, y
        counts[x, y] += 1
    result = agreement(a, b)
    matrix = [[counts[x, y] for y in codes] for x in codes]
    by_code = {}
    for i, code in enumerate(codes):
        first, second = sum(matrix[i]), sum(row[i] for row in matrix)
        total = first + second
        by_code[code] = dict(first=first, second=second, both=matrix[i][i],
                             agreement=2*matrix[i][i]/total if total else None)
    return dict(result, codes=codes, matrix=matrix, by_code=by_code)


def local(root, key, review):
    labels, conflicts, _, cases, _ = raters.primary(root, key)
    locked = read(root/'review.json')
    require(digest(locked) == review and locked['key'] == key)
    require(locked['primary'] == digest(labels) and locked['conflicts'] == len(conflicts))
    first, second = (labels[role]['actions'] for role in ('first','second'))
    result = report(((first[k], second[k]) for k in cases), ACTIONS)
    require(result['disagreements'] == len(conflicts))
    return write(root/'agreement.json', dict(summary=result, review=review,
                 synthetic=read(root/'design.json')['synthetic'], provenance_verified=False))


def benchmark(rows):
    header = next(rows)
    require(header[:3] == ['Id1','Act1A1','Act1A2'])
    items = []
    for row in rows:
        require(len(row) >= 3 and row[0].isascii() and row[0].isdigit())
        items.append((int(row[0]), row[1], row[2]))
    freq = Counter(k for k, _, _ in items)
    singles = [(a,b) for k,a,b in items if freq[k] == 1]
    complete = [(a,b) for a,b in singles if '{}' not in (a,b)]
    codes = CODES + ('{}',)
    return dict(rows=len(items), ids=len(freq), duplicate_ids=len(freq)-len(singles),
                removed_rows=len(items)-len(singles), missing=len(singles)-len(complete),
                primary=report(complete,CODES), with_empty=report(singles,codes),
                all_rows=report(((a,b) for _,a,b in items),codes))


def secondary(rows):
    """Exploratory diagnostic only. Never substitute this for first-slot agreement."""
    require(next(rows)[:5] == ['Id1','Act1A1','Act1A2','Act2A1','Act2A2'])
    items = [(int(row[0]), *row[1:5]) for row in rows]
    freq = Counter(k for k, *_ in items)
    n = swapped = overlap = 0
    for k, a, b, c, d in items:
        require(c in CODES+('{}',) and d in CODES+('{}',))
        if freq[k] > 1 or '{}' in (a,b) or a == b:
            continue
        n += 1
        swapped += int(a == d and b == c)
        overlap += int(bool(({a,c} & {b,d}) - {'{}'}))
    return dict(disagreements=n, swapped=swapped, any_common=overlap)


def replay(path):
    plan = Path(__file__).resolve().parents[1]/'docs/studio/v7/acts-plan.md'
    require(sha(plan.read_bytes()) == PLAN)
    data = path.read_bytes()
    require(sha(data) == SOURCE)
    def rows():
        return csv.reader(StringIO(data.decode('latin1'),newline=''),delimiter=';',strict=True)
    result = benchmark(rows())
    result['exploratory'] = secondary(rows())
    require(result['exploratory']['disagreements'] == result['primary']['disagreements'])
    return dict(result, source=SOURCE, plan=PLAN, credit='Sappelli et al. (2016), doi:10.1016/j.ins.2016.03.002')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    commands.add_parser('replay').add_argument('path',type=Path)
    audit = commands.add_parser('audit')
    audit.add_argument('folder',type=Path)
    audit.add_argument('--key',required=True)
    audit.add_argument('--review',required=True)
    args = parser.parse_args()
    if args.mode == 'audit':
        print(local(args.folder,args.key,args.review))
    else:
        print(json.dumps(replay(args.path),ensure_ascii=False,indent=2,allow_nan=False))
