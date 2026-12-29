"""Measure the stability of hypothetical adjudication with four primary ratings."""
from collections import Counter, defaultdict
from itertools import combinations
import argparse
import json
from pathlib import Path
import tarfile
from tools.studio_holdout import require, sha

ARCHIVE = '2882b7464060ac269e5d74b678ac59051b130b3d570a0e6d7dc422181e1da1a9'
PLAN = 'b0861ce244fe09affad0d08414de4c83aceff7c0ce8f135f8613986065d36d55'
PAIRS = tuple(combinations(range(4), 2))
ROOT = '1.1/russian/alignment/original/'


def votes(stream):
    header = [v.split(b';')[0] for v in next(stream).rstrip(b'\r\n').split(b'\t')]
    fields = [b'alignment1', b'alignment2', b'alignment3']
    if not set(fields) & set(header):
        return None
    idx = [header.index(k) for k in [b'file', b'turn'] + fields]
    result = {}
    sequence = []
    for line in stream:
        if line.startswith(b';;'):
            continue
        parts = line.rstrip(b'\r\n').split(b'\t')
        require(len(parts) == len(header))
        rev, turn, *labels = [parts[i] for i in idx]
        require(turn.isdigit())
        sequence.append((rev, turn))
        codes = result.setdefault(turn, set())
        for field in labels:
            if field:
                code = field.split(b':')[0]
                require(code in (b'negative', b'positive'))
                codes.add(code)
    require(sequence)
    return sequence, result


def sample(tables):
    groups = []
    counts = Counter()
    for table in tables.values():
        counts['total'] += 1
        if len(table) < 4:
            counts['incomplete'] += 1
            continue
        require(sorted(table) == [1,2,3,4])
        rows = [table[i] for i in range(1,5)]
        if None in rows:
            counts['missing_fields'] += 1
            continue
        if any(r[0] != rows[0][0] for r in rows):
            counts['unaligned'] += 1
            continue
        counts['included'] += 1
        groups.append([tuple(r[1][turn] for r in rows) for turn in rows[0][1]])
    return groups, dict(counts)


def fraction(changes, disputes):
    return changes / disputes if disputes else None


def audit(groups):
    by_pair = Counter()
    histogram = [0]*5
    partial = []
    for group in groups:
        disputes = changes = 0
        for row in group:
            require(len(row)==4 and all(type(v) is bool for v in row))
            histogram[sum(row)] += 1
            for pair in PAIRS:
                a,b = pair
                if row[a] == row[b]:
                    continue
                c,d = sorted(set(range(4))-set(pair))
                changed = int(row[c] != row[d])
                disputes += 1
                changes += changed
                by_pair[pair,0] += 1
                by_pair[pair,1] += changed
        partial.append((disputes, changes))
    n = sum(histogram)
    require(n > 0)
    total = sum(x for x,y in partial)
    switches = sum(y for x,y in partial)
    require(total == sum(k*(4-k)*count for k,count in enumerate(histogram)))
    require(switches == 4*histogram[2])
    leave = [(switches-y)/(total-x) for x,y in partial if x < total]
    return dict(turns=n, votes=histogram, assignments=6*n, disputes=total, changes=switches,
                rate=fraction(switches,total), leave_one_out=[min(leave),max(leave)] if leave else None,
                undefined_omissions=len(partial)-len(leave),
                pairs=[dict(pair=[a+1,b+1], disputes=by_pair[(a,b),0], changes=by_pair[(a,b),1],
                            rate=fraction(by_pair[(a,b),1],by_pair[(a,b),0])) for a,b in PAIRS])


def replay(path):
    plan = Path(__file__).resolve().parents[1]/'docs/studio/v7/quartet-plan.md'
    require(sha(plan.read_bytes()) == PLAN and sha(path.read_bytes()) == ARCHIVE)
    tables = defaultdict(dict)
    with tarfile.open(path,'r:gz') as corpus:
        for member in corpus:
            if not member.isfile() or not member.name.startswith(ROOT):
                continue
            folder, topic = member.name[len(ROOT):].split('/')
            require(folder in {'annotator1','annotator2','annotator3','annotator4'})
            i = int(folder[-1])
            require(i not in tables[topic])
            with corpus.extractfile(member) as stream:
                tables[topic][i] = votes(stream)
    groups, selection = sample(tables)
    result = dict(plan=PLAN, archive=ARCHIVE, selection=selection,
                  source='University of Washington, AAWD 1.1, https://uakari2.ling.washington.edu/SCIL/')
    for label in (b'negative',b'positive'):
        result[label.decode()] = audit([[tuple(label in codes for codes in row) for row in group]
                                        for group in groups])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    print(json.dumps(replay(parser.parse_args().archive),indent=2,allow_nan=False))
