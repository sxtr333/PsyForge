"""Independent replay of the P and DPG studies from original CSVs, saved Qwen codes and frozen weights."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from hashlib import sha256
from io import TextIOWrapper
from itertools import groupby, islice
from math import fsum, isclose
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile

from tools.studio_learning_verify import compare, load, require, token, uncertainty

ARCHIVE = 'eb78d1128787355734ce05db8a9e0912a6eec5637adf00d278917f5a9dc4b2b0'
PLAN = '84d15322a689ba9aefd4c7800a3dd1ded72a52e023cba1740ccd58c16f124c43'
RECEIPT = '049b0bf9c8fda4e7a816d0eb2da982e60b79c055cc176435c39b409124c009e7'


FORECAST = 'b9897761245c34bb334885793cd6819b9291ad32658075140730b30c7c43c29d'
QWEN = 'bdc2443f02fd3c055e36a5eacc0d8537e50efa96ac7d4ba2929a40f9474f4236'
DPG_ARCHIVE = '4f1205340668611ad5d6731c190df90e8220bcf5e58d40165741db41354248b0'
DPG_PLAN = 'dde04273a7413863cada0a36c28e2b7e2def17569f2dd4bc1c6acff45129da98'
DPG_RECEIPT = '6a683abf996b571ca1589a02f4f1ba90eaa0d01afce185a6b34a7ee120673246'
DPG_FORECAST = '1edfe60a55c56dd8834544949a8b45ce6d4251ba7cc90ee518b205de4a9d22f2'


def _records(stream):
    """Select structural columns, then sort all three records of every round together."""
    table = csv.reader(stream)
    header = next(islice(table, 3, None))
    fields = 'subjectid period city sessionid groupid mgroupid senderscontribution otherscontribution recpun punishment'.split()
    ids = [header.index(k) for k in fields]
    arm = header.index('p')
    for row in table:
        if row and row[arm] == 'P-experiment':
            yield tuple(row[i] for i in ids)


def _participant(rows):
    require(len(rows) == 30)
    require(len({(r[0], r[2]) for r in rows}) == 1)
    past = []
    for i in range(10):
        triple = rows[3*i:3*i+3]
        require(all(int(r[1]) == i+1 for r in triple))
        if i >= 7:
            continue
        own = int(triple[0][6])
        require(0 <= own <= 20 and all(int(r[6]) == own for r in triple))
        if i == 6:
            previous = past[-1][0]
            label = 0 if own < previous else 2 if own > previous else 1
        else:
            received = int(triple[0][8])
            others = sorted(int(r[7]) for r in triple)
            require(0 <= received <= 30 and all(int(r[8]) == received for r in triple))
            require(0 <= others[0] <= others[2] <= 20)
            past.append([own, others, received])
    return past, label


def inputs(d):
    """Recreate histories and partitions in source-independent order. Return held-out y and city indices."""
    d = Path(d)
    receipt = load(d/'receipt', RECEIPT)
    require(receipt['version']['plan'] == PLAN and receipt['version']['archive'] == ARCHIVE)
    archive = d/'original.zip'
    require(sha256(archive.read_bytes()).hexdigest() == ARCHIVE)
    with ZipFile(archive) as z, z.open('HerrmannThoeniGaechterDATA.csv') as raw:
        rows = sorted(_records(TextIOWrapper(raw, encoding='utf-8-sig', newline='')),
                      key=lambda r: (r[0], int(r[1])))
    require(len(rows) == 1120*30)
    cities = sorted({r[2] for r in rows}, key=lambda c: sha256(('pf-goods-v1/'+c).encode()).digest())
    require(len(cities) == 16)
    # A subject, session or group identifier must not occur in two different cities.
    for col in (0, 3, 4, 5):
        require(len({(r[2], r[col]) for r in rows}) == len({r[col] for r in rows}))
    # Confirm each public signal against the other three members, independently of the history file.
    tables = defaultdict(list)
    for r in rows:
        if int(r[1]) <= 6:
            tables[r[4],r[1]].append(r)
    require(len(tables) == 280*6)
    for table in tables.values():
        contributors = {r[0]:int(r[6]) for r in table}
        received = {r[0]:int(r[8]) for r in table}
        require(len(contributors) == 4 and len(table) == 12)
        require(sum(received.values()) == sum(int(r[9]) for r in table))
        for person in contributors:
            visible = sorted(int(r[7]) for r in table if r[0] == person)
            require(visible == sorted(x for u,x in contributors.items() if u != person))
    people = []
    for subject, records in groupby(rows, key=lambda r: r[0]):
        participant = list(records)
        city = participant[0][2]
        past, label = _participant(participant)
        people.append((token([city, subject]), cities.index(city), past, label))
    require(len(people) == 1120)
    people.sort()
    require([p[2] for p in people] == load(d/'inputs', receipt['inputs']))
    train = load(d/'train', receipt['train'])
    test = load(d/'targets', receipt['targets'])
    require([len(train),len(test)] == receipt['sizes'] == [432,688])
    for partition, start in ((train,0),(test,8)):
        require(partition == [dict(i=i,group=c,y=y) for i,(_,c,_,y) in enumerate(people)
                              if start <= c < start+8])
    return [item['y'] for item in test], [item['group'] for item in test]


def external_inputs(d):
    """Build the DPG partition independently, recomputing public totals from four contributions."""
    rec = load(d/'receipt', DPG_RECEIPT)
    require(rec['archive'] == DPG_ARCHIVE and rec['plan'] == DPG_PLAN)
    require(sha256((d/'original.zip').read_bytes()).hexdigest() == DPG_ARCHIVE)
    by_subject, by_table = defaultdict(dict), defaultdict(list)
    with ZipFile(d/'original.zip') as z, z.open('Data/DPG_data.csv') as raw:
        rows = csv.reader(TextIOWrapper(raw, encoding='utf-8-sig', newline=''))
        header = next(rows)
        fields = 'part sessionID subject Group treatment period contribution SumC'.split()
        positions = [header.index(k) for k in fields]
        for row in rows:
            if row[positions[0]] != '4':
                continue
            session, subject, group, treatment, period, own, total = (row[k] for k in positions[1:])
            period, own, total = int(period), int(own), int(total)
            rounds = by_subject[session, subject]
            require(period not in rounds and 0 <= own <= 10)
            rounds[period] = group, treatment, own, total
            by_table[session, group, period].append(own)
    require(len(by_subject) == 180 and len(by_table) == 45*15)
    require(all(len(v) == 4 for v in by_table.values()))
    sessions = Counter(session for session, _ in by_subject)
    require(len(sessions) == 9 and set(sessions.values()) == {20})
    x, labels = [], []
    for session, subject in sorted(by_subject):
        periods = by_subject[session,subject]
        require(set(periods) == set(range(1,16)))
        require(len({r[:2] for r in periods.values()}) == 1)
        group, treatment = periods[1][:2]
        history = []
        for t in range(1,7):
            own, total = periods[t][2:]
            require(total == sum(by_table[session,group,t]))
            history.append([2*own, 2*total])
        difference = periods[7][2] - periods[6][2]
        labels.append(dict(group=session,table=[session,group],condition=treatment,
                           y=0 if difference < 0 else 2 if difference > 0 else 1))
        x.append(history)
    require(len(set(r['condition'] for r in labels)) == 3)
    require(x == load(d/'inputs',rec['inputs']) and labels == load(d/'targets',rec['targets']))
    return x, labels


def _metrics(y, predictions, summary):
    require(set(summary['models']) == set(predictions))
    losses = {}
    for name, probabilities in predictions.items():
        require(len(probabilities) == len(y))
        matrix = [[0]*3 for _ in range(3)]
        losses[name] = []
        for actual, p in zip(y, probabilities, strict=True):
            require(len(p) == 3 and all(type(v) in (int,float) and 0 <= v <= 1 for v in p))
            require(isclose(fsum(p), 1.0, rel_tol=0, abs_tol=1e-10))
            matrix[actual][p.index(max(p))] += 1
            losses[name].append(1.0 - 2*p[actual] + fsum(v*v for v in p))
        accuracy = sum(matrix[j][j] for j in range(3))/len(y)
        compare(dict(brier=fmean(losses[name]),accuracy=accuracy,matrix=matrix),summary['models'][name])
    return losses


def _intervals(losses, groups, primary):
    return {name:uncertainty([x-z for x,z in zip(losses[primary],values,strict=True)],groups)
            for name,values in losses.items() if name != primary}


def scores(y, groups, predictions, report, primary='full'):
    """Check the scores, matrices, paired intervals and leave-one-site-out comparisons."""
    require(len(y) > 0 and len(y) == len(groups) and len(set(groups)) >= 2)
    require(all(type(v) is int and 0 <= v <= 2 for v in y))
    require(primary in predictions)
    losses = _metrics(y,predictions,report)
    compare(_intervals(losses,groups,primary),report['comparisons'])
    return dict(verified=True,people=len(y),cities=len(set(groups)),models=len(losses))


def _segments(y, pred, segments, memberships):
    require(set(segments) == set(memberships))
    for name, indices in memberships.items():
        require(segments[name]['n'] == len(indices))
        _metrics([y[i] for i in indices],{k:[p[i] for i in indices] for k,p in pred.items()},segments[name])


def _direction(a,b):
    return 0 if a > b else 2 if a < b else 1


def _profile(history):
    """Tuple tags keep equality of input bins without importing either feature encoder."""
    events = []
    for row in history:
        own = row[0]
        total = sum(row[1]) if len(row) == 3 else row[1] - own
        position = _direction(total,3*own)
        edge = 0 if own == 0 else 2 if own == 20 else 1
        tags = [('edge',edge), ('own',own//5), ('others',total//15),
                ('position',position)]
        if len(row) == 3:
            penalty = int(row[2] > 0) + int(row[2] > 3)
            tags += [('penalty',penalty),('interaction',position,penalty),
                     ('range',(row[1][-1]-row[1][0])//5)]
        events.append(set(tags))
    return events, [_direction(a[0],b[0]) for a,b in zip(history,history[1:])]


def _normalized(values):
    s = fsum(values)
    return [x/s for x in values]


def _experts(reference, query, code):
    events, past = query
    target = events[-1]
    def match(other):
        return len(target & other)/len(target | other)
    counts = Counter(y for _,y in reference)
    base = _normalized([counts[j] for j in range(3)])
    transition = [10*x for x in base]
    contextual = list(base)
    for (history,actions),label in reference:
        transition[label] += actions[-1] == past[-1]
        contextual[label] += match(history[-1])**4
    recall = list(base)
    for history,label in zip(events[:-1],past,strict=True):
        recall[label] += match(history)**2
    out = dict(base=base,context=_normalized(contextual),memory=_normalized(recall),
               last=[float(past[-1] == j) for j in range(3)],transition=_normalized(transition),
               personal=[past.count(j)/len(past) for j in range(3)],
               interaction=_normalized([contextual[j]*(base[j]+past.count(j)) for j in range(3)]))
    if code is not None:
        out['qwen'] = [float(code == j) for j in range(3)]
    return out


def _weighted(pred, weights):
    return [fsum(pred[k][j]*w for k,w in weights.items()) for j in range(3)]


def _verify_weights(train, groups, codes, fitted):
    """Recreate excluded-city predictions, then test the objective's directional derivatives."""
    full = set('base context memory last transition personal interaction qwen'.split())
    expected = dict(full=full,without_qwen=full-{'qwen'},context_only={'base','context'},
                    history_only={'base','personal','last','transition'})
    require({k:set(w) for k,w in fitted.items()} == expected)
    folds = {held:[row for row,g in zip(train,groups,strict=True) if g!=held] for held in set(groups)}
    cross = [(_experts(folds[g],x,c),y) for (x,y),g,c in zip(train,groups,codes,strict=True)]
    worst = 0.0
    for weights in fitted.values():
        require(min(weights.values()) >= 0 and abs(fsum(weights.values())-1) <= 1e-12)
        # KKT: a shift towards any simplex vertex cannot improve the constrained solution.
        mixtures = [(_weighted(p,weights),p,y) for p,y in cross]
        for k,w in weights.items():
            derivative = 2*fmean(fsum((m[j]-(j==y))*(p[k][j]-m[j]) for j in range(3))
                                 for m,p,y in mixtures)
            derivative += .002*(w - fsum(v*v for v in weights.values()))
            violation = abs(derivative) if w > 1e-10 else max(0,-derivative)
            worst = max(worst,violation)
    require(worst < 1e-8)
    return worst


def _verify_predictions(train, profiles, codes, fitted, predictions, external):
    methods = {k:w for k,w in fitted.items() if not external or k != 'full'}
    methods.update(base={'base':1}, personal={'personal':1})
    if not external:
        methods.update(qwen={'qwen':1},old={'qwen':.5,'base':.5})
    require(set(predictions) == set(methods)|{'stay'})
    for i,(profile,code) in enumerate(zip(profiles,codes,strict=True)):
        experts = _experts(train,profile,code)
        for name,weights in methods.items():
            compare(_weighted(experts,weights),predictions[name][i])
        compare([0,1,0],predictions['stay'][i])


def _report(folder, filename, fixed, y, groups, primary, comparator, segments):
    report = load(folder/filename)
    require(report['version'] == fixed['version'] and report['n'] == len(y) and report['train'] == 432)
    pred = fixed['predictions']
    result = scores(y,groups,pred,report,primary)
    main = report['comparisons'][comparator]
    require(report['advantage'] is (main['interval'][1]<0 and main['leave_one_out'][1]<0))
    _segments(y,pred,report['segments'],segments)
    return result,report


def replay(d, other=None):
    fixed = load(d/'forecast',FORECAST)
    y, cities = inputs(d)
    rec = load(d/'receipt',RECEIPT)
    x = load(d/'inputs',rec['inputs'])
    training = load(d/'train',rec['train'])
    test = load(d/'targets',rec['targets'])
    ai = load(d/'runner/qwen',QWEN)
    require(ai['version']['receipt']==RECEIPT)
    q = ai['codes']
    require(len(q)==len(x) and all(type(i) is int and 0<=i<=2 for i in q))
    require(fixed['version']['qwen']==QWEN and fixed['version']['receipt']==RECEIPT)
    require(fixed['version']['plan']==PLAN and fixed['version']['transfer']==DPG_PLAN)
    profiles = [_profile(row) for row in x]
    train = [(profiles[r['i']],r['y']) for r in training]
    weights = fixed['weights']
    residual = _verify_weights(train,[r['group'] for r in training],[q[r['i']] for r in training],weights)
    ids = fixed['indices']
    require(ids == [r['i'] for r in test])
    _verify_predictions(train,[profiles[i] for i in ids],[q[i] for i in ids],weights,fixed['predictions'],False)
    sections = defaultdict(list)
    for j,i in enumerate(ids):
        sections['edge' if x[i][-1][0] in (0,20) else 'interior'].append(j)
        sections['penalty' if x[i][-1][2]>0 else 'no_penalty'].append(j)
        sections['repeat' if profiles[i][1][-1]==y[j] else 'change'].append(j)
    summary,report = _report(d,'goods.json',fixed,y,cities,'full','old',sections)
    require(report['forecast'] == FORECAST and report['weights'] == weights)
    out = dict(goods=summary,max_kkt_violation=residual)
    if other is not None:
        transfer = load(other/'forecast',DPG_FORECAST)
        require(transfer['version']==fixed['version'] and transfer['source']==FORECAST)
        require(transfer['receipt']==DPG_RECEIPT)
        histories,rows = external_inputs(other)
        pred = transfer['predictions']
        _verify_predictions(train,list(map(_profile,histories)),[None]*len(rows),weights,pred,True)
        labels = [r['y'] for r in rows]
        groups = [r['group'] for r in rows]
        conditions = defaultdict(list)
        for i,r in enumerate(rows):
            conditions[r['condition']].append(i)
        stats,report = _report(other,'dpg.json',transfer,labels,groups,'without_qwen','personal',conditions)
        require(report['forecast']==DPG_FORECAST and report['source']==FORECAST and report['receipt']==DPG_RECEIPT)
        compare([labels.count(i)/len(labels) for i in range(3)],report['observed'])
        compare([fmean(x) for x in zip(*pred['without_qwen'])],report['estimated'])
        by_table = _intervals(_metrics(labels,pred,report),[tuple(r['table']) for r in rows],'without_qwen')
        compare(by_table['personal'],report['table'])
        out['dpg'] = dict(verified=True,sessions=stats['cities'],people=len(labels),
                          models=len(pred),comparisons_45_groups=by_table)
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path,nargs='?',default=Path('runs/studio/goods'))
    parser.add_argument('--external', type=Path,help='optional directory with frozen DPG files')
    parser.add_argument('--forecast', default=FORECAST,help='check the internally recorded forecast SHA-256')
    args = parser.parse_args()
    require(args.forecast==FORECAST)
    print(json.dumps(replay(args.directory,args.external),indent=2,allow_nan=False))
