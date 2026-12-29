"""Fit on development sessions and seal predictions before reading outcomes."""
import argparse
from pathlib import Path
from statistics import fmean
from psyforge.studio import choice_model as model
from tools import studio_learning_inputs as src
from tools.studio_cooperation import check, encode, sha, save, SOURCE
from tools.studio_learning_inputs import read, PLAN, MODEL, DOCS

CREDIT = 'J. Poncela-Casasnovas et al. https://zenodo.org/records/1127154. Derived game choice models and aggregates, CC BY-SA 4.0.'


def scripts():
    return {path.name: sha(path.read_bytes()) for path in map(Path, (__file__, model.__file__, src.__file__))}


def examples(train):
    for row in train:
        h = row['item']['history']
        for i in range(1, len(h)):
            s, t, a, _ = h[i]
            yield row['session'], dict(S=s, T=t, history=h[:i]), int(a == 'C'), None
        yield row['session'], row['item'], row['y'], None


def training(root, key):
    manifest, items = src.verify(root/'blind', key)
    rows = read(root/'training', manifest['training'])
    check(len(rows) == 159 and len({r['session'] for r in rows}) == 15)
    check([r['item'] for r in rows] == items[:len(rows)])
    return rows, items


def fit(root, key):
    rows, _ = training(root, key)
    samples = list(examples(rows))
    result = dict(source=SOURCE, plan=PLAN, receipt=key, scripts=scripts(), credit=CREDIT,
                  learned=model.select(samples, 'learned'), situation=model.select(samples, 'situation'))
    return save(root/'model', result)


def probabilities(models, item, q=None):
    h = item['history']
    result = dict(learned=model.predict(models['learned'], item),
                  situation=model.predict(models['situation'], item),
                  personal=fmean(row[2] == 'C' for row in h), last=int(h[-1][2] == 'C'))
    if q is not None:
        result.update(qwen=q, calibrated=model.predict(models['calibrated'], item, q))
    return result


def predict(root, key, fitted, qwen):
    rows, items = training(root, key)
    weights = read(root/'model', fitted)
    check(weights['receipt'] == key and weights['scripts'] == scripts() and weights['plan'] == PLAN)
    output = read(root/'blind'/'qwen', qwen)
    check(output['receipt'] == key and output['settings']['model_digest'] == MODEL)
    qs = output['predictions']
    for item, row in zip(items, qs, strict=True):
        check(row['key'] == sha(encode(item)) and 0 <= row['p'] <= 1)
    samples = [(r['session'], r['item'], r['y'], p['p'])
               for r, p in zip(rows, qs[:len(rows)], strict=True)]
    weights.update(calibrated=model.fit(samples, 'calibrated', 10), qwen=qwen, initial=fitted)
    results = [dict(key=q['key'], p=probabilities(weights, item, q['p']))
               for item, q in zip(items[len(rows):], qs[len(rows):], strict=True)]
    model_key = save(root/'weights', weights)
    return save(root/'predictions', dict(receipt=key, model=model_key, results=results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('fit', 'predict'))
    parser.add_argument('directory', type=Path)
    parser.add_argument('receipt')
    parser.add_argument('--fitted')
    parser.add_argument('--qwen')
    args = parser.parse_args()
    check(sha((DOCS/'learning-plan.md').read_bytes()) == PLAN)
    print(fit(args.directory, args.receipt) if args.stage == 'fit' else
          predict(args.directory, args.receipt, args.fitted, args.qwen))
