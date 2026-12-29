"""Independent verification from the two source archives and a sealed Chen forecast."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from io import TextIOWrapper
from itertools import islice
import json
from math import exp, fsum, isclose, isfinite
from pathlib import Path
from random import Random
from statistics import fmean
import struct
from zipfile import ZipFile

HERRMANN = 'eb78d1128787355734ce05db8a9e0912a6eec5637adf00d278917f5a9dc4b2b0'
CHEN = '93e83f4aeceba754bb7237ce6e64ffcd8613045f5d52b2278e25985d3af79be8'
PLAN = '6a67e264054b74ccf42f53b58181c9fcf1a598226082dbdb011a991aba0e5018'
FORECAST = 'ab673cf9e7e9ed07566cd12cfa33914f48aa1943e40e869ef43ea1a3ee3a6e82'
CLASSES = range(3)
# Frozen without_qwen weights from the original transfer, prior to the Chen experiment.
TRANSFER = dict(base=0, context=.19558949356596075, interaction=.5072270343191602,
                last=0, memory=0, personal=.020806099878602647, transition=.2763773722362765)


def verify(ok, detail):
    if not ok:
        raise ValueError('Verification failed: ' + detail)


def close(a, b, name):
    if isinstance(a, (tuple, list)):
        verify(isinstance(b, list) and len(a) == len(b), name)
        for first, second in zip(a, b):
            close(first, second, name)
    else:
        verify(type(b) in (int, float) and isclose(a, b, rel_tol=0, abs_tol=1e-11), name)


def direction(a, b):
    return 0 if b < a else 2 if b > a else 1


def source(path):
    """Reconstruct all peer features from the four senders, not the recorded peer column."""
    verify(sha256(path.read_bytes()).hexdigest() == HERRMANN, 'source archive')
    people = defaultdict(dict)
    tables = defaultdict(dict)
    with ZipFile(path) as archive, archive.open('HerrmannThoeniGaechterDATA.csv') as raw:
        stream = TextIOWrapper(raw, encoding='utf-8-sig', newline='')
        for row in csv.DictReader(islice(stream, 3, None)):
            if row['p'] != 'P-experiment':
                continue
            person = row['city'], row['subjectid']
            round_id = int(row['period'])
            if round_id > 7:
                continue
            table = row['groupid'], round_id
            value = int(row['senderscontribution'])
            item = table, value, int(row['recpun'])
            verify(people[person].setdefault(round_id, item) == item, 'inconsistent source')
            tables[table][person] = value
    cities = {city for city, _ in people}
    verify(len(cities) == 16 and len(people) == 1120, 'source size')
    first = sorted(cities, key=lambda c: sha256(('pf-goods-v1/' + c).encode()).digest())[:8]
    train = []
    for person, rounds in people.items():
        if person[0] not in first:
            continue
        history = []
        for t in range(1, 7):
            table, own, penalty = rounds[t]
            peers = [n for u, n in tables[table].items() if u != person]
            verify(len(peers) == 3, 'source table')
            history.append((own, sum(peers), max(peers)-min(peers), penalty))
        train.append((history, direction(history[-1][0], rounds[7][1])))
    verify(len(train) == 432, 'train size')
    return train


def stata(path):
    """Derive the Stata 118 row layout from its type codes, then bind fields by name."""
    with ZipFile(path) as archive:
        member, = [m for m in archive.infolist() if m.filename.endswith('/result1/result1_data.dta')]
        verify(member.file_size < 2_000_000, 'target table size')
        raw = archive.read(member)
    verify(sha256(raw).hexdigest() == CHEN, 'target source table')

    def section(tag):
        return raw.split(b'<' + tag + b'>', 1)[1].split(b'</' + tag + b'>', 1)[0]

    verify(section(b'release') == b'118' and section(b'byteorder') == b'LSF', 'Stata version')
    fields = section(b'varnames')
    names = [fields[i:i+129].partition(b'\0')[0].decode() for i in range(0, len(fields), 129)]
    formats = {65526:'d', 65527:'f', 65528:'i', 65529:'h', 65530:'b'}
    spec = '<' + ''.join(formats[t] for t, in struct.iter_unpack('<H', section(b'variable_types')))
    for values in struct.iter_unpack(spec, section(b'data')):
        yield dict(zip(names, values, strict=True))


def target(path):
    players, tables = defaultdict(dict), defaultdict(dict)
    sessions = defaultdict(set)
    for row in stata(path):
        pid, period = int(row['pid']), int(row['period'])
        session, table = int(row['session_id']), int(row['group_period_id'])
        sessions[session].add(pid)
        verify(period not in players[pid], 'duplicate target round')
        players[pid][period] = row
        tables[session, period, table][pid] = int(row['contribution'])
    verify(len(players) == 256 and len(sessions) == 16, 'target size')
    verify(all(len(ids) == 16 for ids in sessions.values()), 'session size')
    verify(len(tables) == 640 and all(len(t) == 4 for t in tables.values()), 'target table size')
    histories, labels, blocks = [], [], []
    sections = defaultdict(list)
    for i, pid in enumerate(sorted(players)):
        rounds = players[pid]
        verify(set(rounds) == set(range(1, 11)), 'missing target round')
        (session, matching, treatment), = {(int(v['session_id']), int(v['matching']), int(v['treatment']))
                                           for v in rounds.values()}
        history = []
        for period in range(1, 7):
            row = rounds[period]
            table = tables[session, period, int(row['group_period_id'])]
            verify(sum(table.values()) == row['sumc'], 'inconsistent target total')
            history.append((table[pid], sum(v for u,v in table.items() if u != pid)))
        last = history[-1][0]
        histories.append(history)
        labels.append(direction(last, rounds[7]['contribution']))
        blocks.append(session)
        sections['fixed' if not matching else 'random'].append(i)
        sections['simultaneous' if treatment == 1 else 'leader'].append(i)
        sections['edge' if last in (0, 20) else 'interior'].append(i)
    return histories, labels, blocks, sections


def counts(past):
    moves = [direction(a[0], b[0]) for a,b in zip(past, past[1:])]
    return [moves.count(c) for c in CLASSES]


def normalize(weights):
    return [v/fsum(weights) for v in weights]


def mask(values, last):
    return normalize([values[0] if last else 0, values[1], values[2] if last < 20 else 0])


def regression(past, beta, social):
    x, peer = zip(*[r[:2] for r in past])
    step = (x[-1] - x[-2])/20
    v = [1, x[-1]/20, int(x[-1]==0), int(x[-1]==20), sum(x)/120, step,
         *normalize(counts(past)), abs(step)]
    if social:
        gap = (3*x[-1] - peer[-1])/60
        v.extend([peer[-1]/60, sum(peer)/360, (peer[-1]-peer[-2])/60, gap, abs(gap)])
    scores = [fsum(w*f for w,f in zip(row, v, strict=True)) for row in beta]
    return v, mask([exp(z-max(scores)) for z in scores], x[-1])


def gradient(train, beta, social):
    """Stationarity of the strictly convex penalized loss suffices for a global optimum."""
    verify(len(beta)==3 and all(isfinite(v) for row in beta for v in row), 'coefficients')
    terms = [(*regression(h, beta, social), y) for h,y in train]
    worst = 0
    for c in CLASSES:
        for j,w in enumerate(beta[c]):
            derivative = fsum(v[j]*(p[c]-(y==c)) for v,p,y in terms)
            derivative += (2 if j else .02)*w
            worst = max(worst, abs(derivative))
    verify(worst < 1e-6, 'training gradient')
    return worst


def transfer(train, past):
    """Rebuild only the four nonzero terms of the previously published mixture."""
    def state(row):
        level, others = row[:2]
        return (level if level in (0, 20) else -1, level//5, others//15, direction(others,3*level))

    def last(history):
        return direction(history[-2][0], history[-1][0])

    query = state(past[-1])
    move = last(past)
    freq = [sum(y == j for _,y in train)/len(train) for j in CLASSES]
    near = freq.copy()
    step = [10*v for v in freq]
    # The target has four tags. Each training event has these four plus three
    # spread/penalty tags, which cannot match any tag in this transfer.
    for history, outcome in train:
        shared = sum(a == b for a,b in zip(query, state(history[-1])))
        near[outcome] += (shared/(11-shared))**4
        step[outcome] += last(history) == move
    n = counts(past)
    components = dict(personal=normalize(n), context=normalize(near), transition=normalize(step),
                      interaction=normalize([near[c]*(freq[c]+n[c]) for c in CLASSES]))
    return [fsum(TRANSFER[k]*v[j] for k,v in components.items()) for j in CLASSES]


def predictions(train, histories, frozen):
    verify(frozen['weights'] == TRANSFER, 'changed transfer weights')
    fits = frozen['coefficients']
    verify(set(fits) == {'social', 'own'}, 'regressions')
    worst = {k:gradient(train, beta, k == 'social') for k,beta in fits.items()}
    models = frozen['predictions']
    verify(set(models) == {'social','own','personal','stay','masked','without_qwen'}, 'models')
    verify(all(len(v) == len(histories) for v in models.values()), 'forecast count')
    for i, past in enumerate(histories):
        prior = transfer(train, past)
        expected = dict(without_qwen=prior, masked=mask(prior, past[-1][0]),
                        personal=normalize(counts(past)), stay=[0,1,0])
        for name, beta in fits.items():
            _, expected[name] = regression(past, beta, name == 'social')
        for name, row in expected.items():
            close(row, models[name][i], 'forecast ' + name)
    return worst


def metrics(models, labels, report, ids):
    verify(set(report['models']) == set(models) and report['n'] == len(ids), 'scorecard shape')
    losses = {}
    for name, rows in models.items():
        matrix = [[0]*3 for _ in CLASSES]
        values = []
        for i in ids:
            p = rows[i]
            close(1, fsum(p), 'probability sum')
            verify(all(0 <= v <= 1 for v in p), 'probability range')
            actual = labels[i]
            matrix[actual][max(CLASSES, key=p.__getitem__)] += 1
            values.append(1 + fsum(v*v for v in p) - 2*p[actual])
        saved = report['models'][name]
        verify(saved['matrix'] == matrix, 'confusion matrix')
        close(fmean(values), saved['brier'], 'mean Brier score')
        close(sum(matrix[j][j] for j in CLASSES)/len(ids), saved['accuracy'], 'accuracy')
        losses[name] = values
    return losses


def intervals(losses, blocks, report):
    """All sessions have 16 participants. Bootstrap the paired means of the sessions."""
    comparisons = report['comparisons']
    verify(set(comparisons) == set(losses)-{'social'}, 'comparators')
    for name, saved in comparisons.items():
        sessions = defaultdict(list)
        for a,b,key in zip(losses['social'], losses[name], blocks, strict=True):
            sessions[key].append(a-b)
        means = [fmean(v) for _,v in sorted(sessions.items())]
        verify(saved['groups'] == len(means) == 16, 'paired sessions')
        omit = [fmean(means[:j] + means[j+1:]) for j in range(16)]
        rng = Random(73046)
        samples = sorted(fmean(means[int(16*rng.random())] for _ in range(16)) for _ in range(5000))
        close(fmean(means), saved['delta'], 'difference')
        close([samples[125],samples[4874]], saved['interval'], 'bootstrap')
        close([min(omit),max(omit)], saved['leave_one_out'], 'session omissions')
        if name == 'without_qwen':
            verify(report['advantage'] is (samples[4874] < 0 and max(omit) < 0), 'decision')


def replay(goods, leaders):
    lock = (leaders/'forecast').read_bytes()
    verify(sha256(lock).hexdigest() == FORECAST, 'forecast seal')
    frozen = json.loads(lock)
    report = json.loads((leaders/'leaders.json').read_bytes())
    verify(report['forecast'] == FORECAST and report['receipt'] == frozen['receipt'], 'report seal')
    version = frozen['version']
    verify(version == report['version'] and version['plan'] == PLAN and version['data'] == CHEN,
           'study version')
    train = source(goods/'original.zip')
    verify(report['train'] == len(train), 'training size')
    histories, labels, blocks, sections = target(leaders/'original.zip')
    residual = predictions(train, histories, frozen)
    models = frozen['predictions']
    losses = metrics(models, labels, report, range(len(labels)))
    intervals(losses, blocks, report)
    verify(set(report['segments']) == set(sections), 'segments')
    for key, ids in sections.items():
        metrics(models, labels, report['segments'][key], ids)
    return dict(verified=True, forecast=FORECAST, train=len(train), people=len(labels),
                sessions=len(set(blocks)), models=len(models), segments=len(sections),
                comparisons=len(report['comparisons']), max_abs_gradient=residual)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('goods', type=Path)
    parser.add_argument('leaders', type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.goods, args.leaders), indent=2, allow_nan=False))
