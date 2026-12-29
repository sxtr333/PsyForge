"""Independent replay of the fixed-partner test from the two original tables.

No network, generated labels or model service. Read-only. Only aggregates leave
the calculation. Run python3 -m tools.studio_fixed_verify [DIR] [--report FILE].
"""
import argparse
import csv
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from statistics import fmean

from tools.studio_learning_verify import (
    CORE, WEIGHTS, compare, load, probability, require, summarize, token, vector,
)

DOCS = Path('docs/studio/v7')
RECEIPT = 'c4ec1132b2bd8746a5eec065a6ff19d7546cfb14d17727dc8da4c8c02af8e527'
FORECAST = '4014f291a989754782bebfcaa84856837435244da6c3e604ee897a0a3e7558e1'


def first_matches(path, digest, lengths):
    """Index both sides by player and round; check reciprocal links each round."""
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest)
    lines = iter(raw.decode('latin1').splitlines())
    header = next(line for line in lines if 'supergame' in line.split('\t')).split('\t')
    seen = {}
    decisions = {}
    sessions = {}
    for fields in csv.reader(lines, delimiter='\t'):
        if not fields:
            continue
        row = dict(zip(header, fields, strict=True))
        if row['supergame'] != '1' or int(row['horizon']) not in lengths:
            continue
        uid, partner, session = row['id'], row['oid'], row['session']
        paper = row.get('paper', 'training')
        require(sessions.setdefault(session, paper) == paper)
        horizon, n = int(row['horizon']), int(row['round'])
        require(1 <= n <= horizon and uid != partner and (uid, n) not in decisions)
        reward, low, high, punishment = (float(row[k]) for k in 'rstp')
        require(high > reward > punishment > low and row['coop'] in ('0', '1'))
        facts = (session, paper, horizon, reward, low, high, punishment)
        require(seen.setdefault(uid, (partner, facts)) == (partner, facts))
        decisions[uid, n] = int(row['coop'])
    cases = {}
    for uid, (partner, facts) in seen.items():
        require(seen.get(partner) == (uid, facts))
        session, paper, horizon, r, s, t, p = facts
        require(all((uid, n) in decisions and (partner, n) in decisions for n in range(1, horizon+1)))
        moves = [(decisions[uid, n] << 1) | decisions[partner, n] for n in range(1, horizon)]
        x = dict(moves=moves, S=5+5*(s-p)/(r-p), T=5+5*(t-p)/(r-p))
        y = dict(session=session, pair=min(uid, partner), paper=paper,
                 y=decisions[uid, horizon], key=token(x))
        cases[uid] = (x, y)
    return cases


def frequencies(training):
    """Accumulate sufficient statistics and smooth with exact rational arithmetic."""
    counts = defaultdict(Counter)
    for moves, target in training:
        i, j = moves[-2:]
        for tag in ('all', ('own', j >> 1), ('pair', j), (i, j)):
            counts[tag][target] += 1

    def posterior(tag, strength, prior):
        c = counts[tag]
        return (c[1]+strength*prior) / (strength+c.total())

    base = posterior('all', 2, Fraction(1, 2))
    own = [float(posterior(('own', k), 4, base)) for k in range(2)]
    pair = [posterior(('pair', k), 4, base) for k in range(4)]
    matrix = [[float(posterior((i, j), 8, pair[j])) for j in range(4)] for i in range(4)]
    return dict(base=float(base), own=own, pair=list(map(float, pair)), matrix=matrix)


def forecast(item, fitted, original):
    moves = item['moves']
    s, t = item['S'], item['T']
    require(len(moves) == 9 and all(code in range(4) for code in moves))
    history = [[s, t, 'C' if m >= 2 else 'D', 'C' if m & 1 else 'D'] for m in moves]
    old = probability(original, vector(history, s, t, None))
    i, j = moves[-2:]
    last = int(j >= 2)
    return dict(learned=fitted['matrix'][i][j], base=fitted['base'],
                own=fitted['own'][last], pair=fitted['pair'][j], last=last,
                personal=sum(m >= 2 for m in moves)/9, original=old)


def confusion(probs, answers):
    counts = Counter((y, int(p >= .5)) for p, y in zip(probs, answers, strict=True))
    return [[counts[y, k] for k in range(2)] for y in range(2)]


def by_paper(p, y, papers):
    results = {}
    for name in sorted(set(papers)):
        ids = [i for i, group in enumerate(papers) if name == group]
        require(len(ids) >= 10)
        keep = [i for i, group in enumerate(papers) if name != group]
        errors = {key: fmean((v[i]-y[i])**2 for i in ids) for key, v in p.items()}
        delta = fmean((p['learned'][i]-y[i])**2 for i in keep) - fmean(
            (p['personal'][i]-y[i])**2 for i in keep)
        results[name] = dict(n=len(ids), observed=fmean(y[i] for i in ids),
                             brier=errors, delta_without=delta)
    return results


def replay(root, published=None):
    blind = root/'blind'
    manifest = load(blind/'receipt', RECEIPT)
    protocol = manifest['protocol']
    require(sha256((DOCS/'fixed-plan.md').read_bytes()).hexdigest() == protocol['plan'])
    original = load(DOCS/'learning-model.json', WEIGHTS)
    core = {k: v for k, v in original.items() if k not in ('calibrated', 'qwen', 'initial')}
    require(token(core) == protocol['initial'] == CORE)
    train = first_matches(root/'new.txt', protocol['files']['new'], {4, 8})
    test = first_matches(root/'meta.txt', protocol['files']['meta'], {10})
    require(train.keys().isdisjoint(test) and len(train) == 212 and len(test) == 118)
    for rows, n in ((train, 12), (test, 8)):
        require(len({y['session'] for _, y in rows.values()}) == n)
        require(set(Counter(y['pair'] for _, y in rows.values()).values()) == {2})
    training = [[x['moves'], label['y']] for x, label in train.values()]
    inputs, labels = map(list, zip(*test.values()))
    compare(training, load(blind/'training', manifest['training']))
    compare(inputs, load(blind/'inputs', manifest['inputs']))
    compare(labels, load(root/'outcomes', manifest['outcomes']))
    fitted = frequencies(training)
    forecasts = [dict(key=token(x), p=forecast(x, fitted, core['learned'])) for x in inputs]
    compare(dict(receipt=RECEIPT, weights=fitted, forecasts=forecasts), load(blind/'predictions', FORECAST))
    p = {k: [row['p'][k] for row in forecasts] for k in forecasts[0]['p']}
    y = [row['y'] for row in labels]
    groups = {k: [row[k] for row in labels] for k in ('session', 'pair')}
    summary, _ = summarize(p, y, groups)
    matrices = {k: confusion(ps, y) for k, ps in p.items()}
    papers = by_paper(p, y, [row['paper'] for row in labels])
    require(len(papers) == 3)
    main = summary['comparisons']['personal']
    advantage = (all(v['interval'][1] < 0 for v in main.values())
                 and main['session']['leave_one_out'][1] < 0
                 and all(v['delta_without'] < 0 for v in papers.values()))
    summary.update(confusion=matrices, papers=papers, advantage=advantage, protocol=protocol,
                   weights=fitted, receipt=RECEIPT, forecast=FORECAST)
    report = load(root/'score.json')
    compare(summary, {k: v for k, v in report.items() if k != 'credit'})
    if published:
        compare(report, load(published))
    return dict(training=len(training), test=len(y), confusion=matrices, primary=main,
                brier={k:v['brier'] for k, v in summary['models'].items()},
                without_paper=sorted(v['delta_without'] for v in papers.values()),
                advantage=advantage, credit=report['credit'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', nargs='?', type=Path, default=Path('runs/studio/fixed-data'))
    parser.add_argument('--report', type=Path, default=DOCS/'learning-fixed.json')
    args = parser.parse_args()
    print(json.dumps(replay(args.folder, args.report), sort_keys=True))
