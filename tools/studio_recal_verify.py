"""Read-only independent audit after scoring the day 4 to day 6 transfer."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import fmean

from tools.studio_helping_verify import (CONTEXT, DOCS, MODEL, PAST, STATE,
                                         check_fit, digest, probability)
from tools.studio_learning_verify import compare, load, require, summarize, token, uncertainty

RECEIPT = '5d179bf1c2d2e25e64d22b4f4d832670317564c0926ac16b9cd48b629c38c5be'
PLAN = '69eac54e3c979506337d7dfeab92c9046bb9c35712dc311b170dc217d88154f2'
PROMPTS = '0ba005703cc97f2306d83f41ed986f478836e018afb65ebdacb258bfde0fcd4e'


def reconstruct(rows):
    """Rebuild without shifting indices. Future availability only assigns a cohort."""
    people = defaultdict(dict)
    for row in rows:
        who = row['id']
        day, slot = int(row['day']), int(row['beep'])
        n = (day-1)*5 + slot
        require(who and 1 <= day <= 7 and 1 <= slot <= 5)
        require(n == int(row['counter']) and n not in people[who])
        people[who][n] = row
    cases = []
    for who, events in people.items():
        responded = {i for i, row in events.items() if row['helping_binary'] != 'NA'}
        day = 4 if {33, 34} <= responded else 6
        target = (day-1)*5+4
        if not {target-1, target} <= responded:
            continue
        ns = sorted(i for i in responded if i < target)
        previous = events[target-1]
        if (len(ns) < 6 or len({int(events[i]['day']) for i in ns}) < 3
                or any(previous[k] == 'NA' for k in CONTEXT | STATE)):
            continue
        times = [24*(int(events[i]['day'])-1)+float(events[i]['ema_time']) for i in ns+[target]]
        require(all(map(isfinite, times)) and all(a < b for a, b in zip(times, times[1:])))
        x = {k: float(previous[k]) for k in CONTEXT | STATE}
        require(all(x[k] in (0, 1) for k in CONTEXT) and all(0 <= x[k] <= 100 for k in STATE))
        answers = [int(events[i]['helping_binary']) for i in ns]
        label = int(events[target]['helping_binary'])
        require(set(answers+[label]) <= {0, 1})
        rate = fmean(answers)
        fourths = [v for i, v in zip(ns, answers) if int(events[i]['beep']) == 4]
        x.update(personal=rate, last=answers[-1], count=len(ns), recent=fmean(answers[-3:]),
                 same_slot=(2*rate+sum(fourths))/(2+len(fourths)))
        cases.append((sha256(b'recal-v1:'+who.encode()).digest(), dict(day=str(day), x=x), label))
    return [(item, y) for _, item, y in sorted(cases)]


def check_cache(blind, item, settings, q):
    require(token(item) == q['key'])
    prompt = settings['prompt'][item['day']]+json.dumps(item['x'], separators=(',', ':'), sort_keys=True)
    body = dict(settings['body'], prompt=prompt)
    p = load(blind/token([settings, body]))
    require(type(p) in (int, float) and 0 <= p <= 1 and p == q['p'] == round(p, 2))
    return p


def check_settings(settings):
    require(settings['protocol'] == PLAN and settings['model_digest'] == MODEL)
    require(settings['runner'] == digest(Path(__file__).with_name('studio_casino_predict.py')))
    require(token(settings['prompt']) == PROMPTS)
    require(settings['body'].keys() == {'model', 'stream', 'format', 'options'})
    require(settings['body']['model'] == 'qwen2.5:14b-instruct' and settings['body']['stream'] is False)
    require(settings['body']['format'] == dict(type='object', required=['percent'],
            additionalProperties=False, properties=dict(percent=dict(type='integer', minimum=0, maximum=100))))
    require(settings['body']['options'] == dict(seed=73102, temperature=0, num_ctx=4096, num_predict=64))


def verify_metrics(p, y, result):
    ids = range(len(y))
    summary, matrix = summarize(p, y, {'person': ids})
    primary = summary['comparisons']['qwen']['person']
    delta = [(a-outcome)**2-(b-outcome)**2
             for a, b, outcome in zip(p['combined'], p['history'], y, strict=True)]
    summary.update(primary='qwen', advantage=max(primary['interval']+primary['leave_one_out']) < 0,
                   confusion=matrix, combined_vs_history=uncertainty(delta, ids))
    compare(summary, {k: result[k] for k in summary})
    return primary


def replay(root, forecast, source=None, public=None):
    saved = load(root/'score.json')
    if public is not None:
        compare(load(public), saved)
    require(forecast and saved['forecast'] == forecast)
    source = source or root.parent/'openesm'/'helping.tsv'
    blind = root/'blind'
    receipt = load(blind/'receipt', RECEIPT)
    protocol = receipt['protocol']
    require(protocol['previous']['source'] == digest(source))
    require(protocol['previous']['plan'] == digest(DOCS/'helping-plan.md'))
    require(protocol['plan'] == PLAN == digest(DOCS/'recal-plan.md'))
    require(protocol['script'] == digest(Path(__file__).with_name('studio_recal_inputs.py')))
    scripts = ('studio_helping.py', 'studio_helping_inputs.py', 'studio_learning_score.py')
    previous = {s: digest(Path(__file__).with_name(s)) for s in scripts}
    require(previous['studio_helping_inputs.py'] == protocol['previous']['script'])
    version = dict(previous=previous, inputs=protocol, program=digest(Path(__file__).with_name('studio_recal.py')))
    sealed = load(root/'predictions', forecast)
    require(sealed['version'] == saved['version'] == version and sealed['weights'] == saved['weights'])
    require(sealed['qwen'] == saved['qwen'])
    qwen = load(blind/'qwen', sealed['qwen'])
    require(qwen['receipt'] == sealed['receipt'] == saved['receipt'] == RECEIPT)
    require(qwen['settings'] == saved['settings'])
    check_settings(qwen['settings'])
    with source.open(encoding='utf-8-sig', newline='') as stream:
        cases = reconstruct(csv.DictReader(stream, delimiter='\t'))
    compare([item for item, _ in cases], load(blind/'inputs', receipt['inputs']))
    for d, name in [('4', 'training'), ('6', 'outcomes')]:
        expected = [dict(key=token(item), y=y) for item, y in cases if item['day']==d]
        compare(expected, load(root/name, receipt[name]))
    train, test = [], []
    for (item, y), q in zip(cases, qwen['predictions'], strict=True):
        value = check_cache(blind, item, qwen['settings'], q)
        x = dict(item['x'], qwen=value)
        if item['day'] == '4':
            train.append((x, y))
        else:
            test.append((x, y, token(item)))
    require(saved['training'] == len(train) == 327 and len(test) == 167)
    models = sealed['weights']
    fields = {'learned': {'qwen'}, 'history': PAST, 'combined': PAST | {'qwen'}}
    require(models.keys() == set(fields) | {'base'})
    compare(fmean(y for _, y in train), models['base'])
    for k, names in fields.items():
        check_fit(models[k], names, train)
    forecasts = defaultdict(list)
    for (x, _, key), pred in zip(test, sealed['predictions'], strict=True):
        require(key == pred['key'])
        values = {k: probability(models[k], x) for k in fields}
        values.update(qwen=x['qwen'], base=models['base'], personal=x['personal'], last=x['last'])
        compare(values, pred['p'])
        for k, v in values.items():
            forecasts[k].append(v)
    primary = verify_metrics(forecasts, [y for _, y, _ in test], saved)
    return dict(training=len(train), test=len(test), primary=primary, advantage=saved['advantage'],
                forecast=forecast, score=digest(root/'score.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path, default=Path('runs/studio/recal'))
    parser.add_argument('--forecast', required=True)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--public', type=Path)
    a = parser.parse_args()
    print(json.dumps(replay(a.directory, a.forecast, a.source, a.public), ensure_ascii=False))
