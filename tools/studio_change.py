"""Preregistered category changes derived from the existing frozen choice model."""
import argparse
from math import fsum
from pathlib import Path
import random
import stat
from statistics import fmean

from tools import studio_holdout as h, studio_memory_control as memory
from tools import studio_intake as intake
from tools.studio_holdout import ACTIONS, digest, read, require, sha, write

PROTOCOL = memory.PROTOCOL.with_name('change-plan.md')
EXPECTED = '0157185cd02396c1f13e0cc48d9b5b00f008741ed35c5911993af51d2e766c77'
FILES = {'input.json', 'receipt.json'}
PRIMARY = 'development_change'


def operator_folder(folder, predicting):
    """Check all entries before reading study files. No system-wide sandbox implied."""
    allowed = FILES | ({'change-lock.json'} if predicting else set())
    require(folder.resolve() == folder.absolute() and folder.is_dir(), 'Нужна отдельная папка без ссылок')
    items = list(folder.iterdir())
    require({p.name for p in items} == allowed, 'В папке оператора должны быть только разрешённые файлы')
    for p in items:
        s = p.lstat()
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, 'Запрещены ссылки и специальные файлы')


def check_rows(data):
    signatures = set()
    for row in data['development'] + data['test']:
        key = (tuple((intake.normalize(e['event']), e['action']) for e in row['history']),
               intake.normalize(row['event']))
        require(key not in signatures, 'Повтор нормализованной истории')
        signatures.add(key)
        aliases = {}
        for e in row['history'] + [row]:
            if 'who' in e:
                who = e['who']
                require(who == ' '.join(who.split()) and
                        aliases.setdefault(intake.normalize(who), who) == who,
                        'Используйте одно написание для одного собеседника')


def last(r):
    return r['history'][-1]['action']


def controls(data):
    dev = data['development']
    rate = fmean(last(r) != r['action'] for r in dev)
    refs = memory.controls(data)
    result = {}
    for r in data['test']:
        key, act = r['id'], last(r)
        i = ACTIONS.index(act)
        result[key] = dict(development_change=rate, repeat=0.0,
                           base=1-sum(v['action'] == act for v in dev)/len(dev),
                           **{name:1-v[key][i] for name,v in refs.items()})
    return result


def lock(data, public, receipt, api):
    h.check_receipt(data, public, receipt)
    check_rows(data)
    require(sha(PROTOCOL.read_bytes()) == EXPECTED)
    plan = h.register(data, public, receipt, api)
    proof = memory.lock(data, public, receipt, plan, digest(plan))
    return dict(plan=plan, memory=proof, protocol=EXPECTED, primary=PRIMARY,
                controls=digest(controls(data)), program=sha(Path(__file__).read_bytes()),
                normalizer=sha(Path(intake.__file__).read_bytes()))


def verify(data, public, receipt, ticket, registration):
    require(digest(ticket) == registration, 'Неверная квитанция плана смены категории')
    api = h.offline_api(ticket['plan']['model_plan'], public['design']['mode'])
    require(lock(data, public, receipt, api) == ticket, 'Изменились версия, входы или план')


def operator(folder, receipt, registration=None, api=h.basic.local):
    predicting = registration is not None
    operator_folder(folder, predicting)
    data, public = read(folder/'input.json'), read(folder/'receipt.json')
    def guarded(*args):
        operator_folder(folder, predicting)
        return api(*args)
    if not predicting:
        result = lock(data, public, receipt, guarded)
        name = 'change-lock.json'
    else:
        ticket = read(folder/'change-lock.json')
        verify(data, public, receipt, ticket, registration)
        plan = ticket['plan']
        result = h.predict(data, public, receipt, plan, digest(plan), guarded)
        verify(data, public, receipt, read(folder/'change-lock.json'), registration)
        name = 'forecast.json'
    operator_folder(folder, predicting)
    require(data == read(folder/'input.json') and public == read(folder/'receipt.json'))
    return write(folder/name, result)


def derived(data, forecast, mode):
    codes = (forecast['results'][forecast['plan']['primary']] if mode == 'panel'
             else forecast['predictions'])
    result = controls(data)
    require(set(result) == set(codes))
    for row in data['test']:
        i, k = ACTIONS.index(last(row)), row['id']
        result[k]['primary'] = 1 - (forecast['base'][i] + int(codes[k] == i))/2
    require(all(-1e-12 <= p <= 1+1e-12 for values in result.values() for p in values.values()))
    return result


def compare(deltas, spec):
    rng = random.Random(spec['seed'])
    n = len(deltas)
    count = spec['bootstrap']
    require(n >= 2 and n == spec['n'] and count == 5000 and spec['seed'] == 73043)
    boot = sorted(fmean(rng.choices(deltas, k=n)) for _ in range(count))
    return dict(delta=fmean(deltas), interval=[boot[124], boot[4874]],
                leave_one_out_max=(fsum(deltas)-min(deltas))/(n-1))


def evaluate(data, probs, outcomes, spec):
    previous = {r['id']:last(r) for r in data['test']}
    require(set(previous) == set(probs) == set(outcomes))
    keys = sorted(previous)
    names = list(probs[keys[0]])
    y = [int(previous[k] != outcomes[k]) for k in keys]
    errors = {name:[(probs[k][name]-v)**2 for k,v in zip(keys,y,strict=True)] for name in names}
    comparisons = {name:compare([a-b for a,b in zip(errors['primary'], errors[name], strict=True)],spec)
                   for name in names if name != 'primary'}
    groups = {}
    for label,flag in [('changed',1), ('stable',0)]:
        ids = [i for i,v in enumerate(y) if v == flag]
        groups[label] = dict(n=len(ids), brier={k:fmean(e[i] for i in ids) for k,e in errors.items()}
                             if len(ids) >= 10 else None)
    return dict(n=len(keys), observed=fmean(y), variation=len(set(y)) > 1,
                previous_other=sum(a == 'Другое' for a in previous.values()),
                target_other=sum(a == 'Другое' for a in outcomes.values()),
                predicted={name:fmean(probs[k][name] for k in keys) for name in names},
                brier={name:fmean(vals) for name,vals in errors.items()},
                comparisons=comparisons, **groups)


def score(data, labels, docs, design, nonce, receipt, ticket, registration, record, key):
    public = h.receipt(data, labels, docs, design, nonce)
    verify(data, public, receipt, ticket, registration)
    plan, proof = ticket['plan'], ticket['memory']
    args = (data, labels, docs, design, nonce, receipt, plan, digest(plan), record, key)
    original = h.score(*args)
    remembered = memory.score(*args, proof, digest(proof))
    probabilities = derived(data, record['forecast'], design['mode'])
    targets = dict(resolved=h.basic.check_labels(labels, probabilities)[0],
                   first=labels['first']['actions'], second=labels['second']['actions'])
    by_label = {name:evaluate(data, probabilities, vals, plan['model_plan']) for name,vals in targets.items()}
    return dict(assessment=original['assessment'], provenance_verified=False, primary=PRIMARY,
                receipt=receipt, registration=registration, forecast=key,
                original_score=digest(original), memory_score=digest(remembered), results=by_label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest='stage', required=True)
    for name in ('register','predict','score'):
        step = steps.add_parser(name)
        step.add_argument('folder', type=Path)
        step.add_argument('--receipt', required=True)
        if name != 'register':
            step.add_argument('--registration', required=True)
        if name == 'score':
            step.add_argument('--key', required=True)
    args = parser.parse_args()
    root = args.folder
    if args.stage != 'score':
        return operator(root, args.receipt, getattr(args, 'registration', None))
    result = score(read(root/'input.json'), read(root/'labels.json'), h.documents(root),
                   read(root/'design.json'), read(root/'private.json')['nonce'], args.receipt,
                   read(root/'change-lock.json'), args.registration, read(root/'forecast.json'), args.key)
    return write(root/'change-score.json', result)


if __name__ == '__main__':
    print(main())
