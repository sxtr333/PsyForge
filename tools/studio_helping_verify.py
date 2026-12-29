"""Independent offline audit of 0049. Requires the private archive after scoring.

No refitting, model calls or participant-level output. Only the archived model
settings, weights and Qwen probabilities are taken as inputs to predictions.
"""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import exp, fsum, isfinite
from pathlib import Path
from statistics import fmean, pstdev

# Shared offline cross-checks, independent of the fitting and scoring programs.
from tools.studio_learning_verify import compare, load, require, summarize, token

RECEIPT = '4aa27d709b08165699dbe89026156ca748b312e3a52f656c535525f0397a04d2'
FORECAST = 'f2a0e05cf8459dd864017cdb8dd4e6dc34eff6d415b396f64fbf430df6775a4c'
PLAN = '97a23b935a034d6874632975dd2a5b4594cb2fa2fdc658ba1cb1165bfffee22e'
MODEL = '7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6'
PROMPT = '291e4e12c0b8a4e7cae60a5531d95e2abff94bfd53a2b4612ca256617004eb53'
DOCS = Path(__file__).resolve().parents[1]/'docs/studio/v7'
PAST = {'personal', 'recent', 'last', 'count', 'same_slot'}
CONTEXT = {'social_binary', 'freetime'}
STATE = {'stressed', 'valence_mood', 'calmness_mood', 'energy_mood'}
FIELDS = {'history': PAST, 'context': PAST | CONTEXT, 'learned': PAST | CONTEXT | STATE}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reconstruct(rows):
    people = defaultdict(dict)
    for row in rows:
        who = row['id']
        day, slot = int(row['day']), int(row['beep'])
        n = (day-1)*5 + slot
        require(who and 1 <= day <= 7 and 1 <= slot <= 5)
        require(n == int(row['counter']) and n not in people[who])
        people[who][n] = row
    excluded, eligible = Counter(), []
    for who, events in people.items():
        reported = {n: int(row['helping_binary']) for n, row in events.items()
                    if n <= 34 and row['helping_binary'] != 'NA'}
        require(set(reported.values()) <= {0, 1})
        if not {33, 34} <= reported.keys():
            excluded['response'] += 1
            continue
        if not float(events[33]['ema_time']) < float(events[34]['ema_time']):
            excluded['order'] += 1
            continue
        y = reported.pop(34)
        ns = sorted(reported)
        if (len(ns) < 6 or len({int(events[n]['day']) for n in ns}) < 3
                or any(events[33][k] == 'NA' for k in CONTEXT | STATE)):
            excluded['prior_or_state'] += 1
            continue
        # Hours from the survey day's midnight, occasionally beyond 24.
        times = [24*((n-1)//5)+float(events[n]['ema_time']) for n in ns+[34]]
        require(all(map(isfinite, times)) and all(a < b for a, b in zip(times, times[1:])))
        x = {k: float(events[33][k]) for k in CONTEXT | STATE}
        require(all(x[k] in (0, 1) for k in CONTEXT) and all(0 <= x[k] <= 100 for k in STATE))
        rate = sum(reported.values())/len(ns)
        fourths = [reported[n] for n in ns if int(events[n]['beep']) == 4]
        x.update(personal=rate, last=reported[33], count=len(ns),
                 recent=sum(reported[n] for n in ns[-3:])/3,
                 same_slot=(2*rate+sum(fourths))/(2+len(fourths)))
        eligible.append((sha256(b'helping-v1:'+who.encode()).digest(), x, y))
    eligible.sort(key=lambda entry: entry[0])
    cut = len(eligible)//2
    counts = dict(total=len(people), excluded=dict(excluded), training=cut, test=len(eligible)-cut)
    cases = [[x, y] for _, x, y in eligible]
    return counts, cases[:cut], cases[cut:]


def probability(model, x):
    z = fsum([model['bias']] + [w*x[k] for k, w in model['coefficients'].items()])
    return 1/(1+exp(-z)) if z >= 0 else exp(z)/(1+exp(z))


def check_fit(model, names, train):
    """The strictly convex penalized loss has a unique stationary point."""
    require(model.keys() == {'bias', 'coefficients'} and model['coefficients'].keys() == names)
    residual = [probability(model, x)-y for x, y in train]
    require(abs(fsum(residual)) < 1e-7)
    for k, weight in model['coefficients'].items():
        col = [x[k] for x, _ in train]
        center, scale = fmean(col), pstdev(col) or 1
        slope = fsum(r*(v-center)/scale for r, v in zip(residual, col))
        require(abs(slope + 10*weight*scale) < 1e-7)


def verify_metrics(forecasts, y, result):
    summary, _ = summarize(forecasts, y, {'person': range(len(y))})
    primary = summary['comparisons']['history']['person']
    summary.update(primary='history', advantage=max(primary['interval']+primary['leave_one_out']) < 0)
    confusion = {}
    for k, probs in forecasts.items():
        counts = Counter((a, int(p >= .5)) for a, p in zip(y, probs, strict=True))
        confusion[k] = [[counts[a, b] for b in (0, 1)] for a in (0, 1)]
        compare(summary['models'][k]['accuracy'], (counts[0, 0]+counts[1, 1])/len(y))
    summary['confusion'] = confusion
    compare(summary, {k: result[k] for k in summary})
    return primary


def replay(root, public=DOCS/'helping.json'):
    saved = load(root/'score.json')  # Do not inspect the archive until the score exists.
    compare(load(public), saved)
    blind = root/'blind'
    receipt = load(blind/'receipt', RECEIPT)
    require(saved['receipt'] == RECEIPT and saved['metadata'] == receipt)
    source = root/'helping.tsv'
    require(receipt['protocol']['source'] == digest(source))
    require(receipt['protocol']['plan'] == PLAN == digest(DOCS/'helping-plan.md'))
    require(saved['forecast'] == FORECAST)
    sealed = load(root/'predictions', FORECAST)
    require(sealed['receipt'] == RECEIPT and sealed['qwen'] == saved['qwen'])
    require(sealed['models'] == saved['weights'] and sealed['program'] == saved['program'])
    scripts = ('studio_helping.py', 'studio_helping_inputs.py', 'studio_learning_score.py')
    require(saved['program'] == {s: digest(Path(__file__).with_name(s)) for s in scripts})
    require(saved['program']['studio_helping_inputs.py'] == receipt['protocol']['script'])
    qwen = load(blind/'qwen', saved['qwen'])
    settings = qwen['settings']
    require(qwen['receipt'] == RECEIPT and settings == saved['settings'])
    require(settings['protocol'] == PLAN and settings['model_digest'] == MODEL)
    require(settings['runner'] == digest(Path(__file__).with_name('studio_casino_predict.py')))
    require(sha256(settings['prompt'].encode()).hexdigest() == PROMPT)
    require(settings['body'].keys() == {'model', 'stream', 'format', 'options'})
    require(settings['body']['model'] == 'qwen2.5:14b-instruct' and settings['body']['stream'] is False)
    require(settings['body']['format'] == dict(type='object', required=['percent'],
            additionalProperties=False, properties=dict(percent=dict(type='integer', minimum=0, maximum=100))))
    require(settings['body']['options'] == dict(seed=73102, temperature=0, num_ctx=4096, num_predict=64))
    with source.open(encoding='utf-8-sig', newline='') as stream:
        counts, train, test = reconstruct(csv.DictReader(stream, delimiter='\t'))
    compare(counts, receipt['counts'])
    compare(train, load(root/'training', receipt['training']))
    compare([x for x, _ in test], load(blind/'inputs', receipt['inputs']))
    compare([dict(key=token(x), y=y) for x, y in test], load(root/'outcomes', receipt['outcomes']))
    models = sealed['models']
    require(models.keys() == set(FIELDS) | {'base'})
    compare(fmean(y for _, y in train), models['base'])
    for k, fields in FIELDS.items():
        check_fit(models[k], fields, train)
    forecasts = defaultdict(list)
    for (x, _), q, pred in zip(test, qwen['predictions'], sealed['predictions'], strict=True):
        require(q['key'] == pred['key'] == token(x))
        body = dict(settings['body'], prompt=settings['prompt']+json.dumps(x, separators=(',', ':'), sort_keys=True))
        p = load(blind/token([settings, body]))
        require(type(p) in (int, float) and 0 <= p <= 1 and p == q['p'] == round(p, 2))
        values = {k: probability(models[k], x) for k in FIELDS}
        values.update(qwen=p, base=models['base'], personal=x['personal'], last=x['last'])
        compare(values, pred['p'])
        for k, v in values.items():
            forecasts[k].append(v)
    primary = verify_metrics(forecasts, [y for _, y in test], saved)
    return dict(counts=counts, primary=primary, advantage=saved['advantage'],
                forecast=saved['forecast'], score=digest(root/'score.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path, default=Path('runs/studio/openesm'))
    a = parser.parse_args()
    print(json.dumps(replay(a.directory), ensure_ascii=False))
