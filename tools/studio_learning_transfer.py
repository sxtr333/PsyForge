"""Frozen transfer from Dr Brain to a new, fixed-partner game."""
from collections import defaultdict
import argparse
import csv
import io
from pathlib import Path
from tools import studio_learning_score as scoring
from tools.studio_learning import DOCS, probabilities, read, scripts, check, save, sha, encode

SOURCE = '17ee3bd93c0f711286526bc93cc7130b834c7a0e01a60a80a10ebf76e95d0d79'
PLAN = '3247da9c53ecc6e4c759cf02f6d4bc8bc8342300fd3ae2d282759be54aab900e'
FROZEN = 'c7b0ce7d328d7c510b37979af132ea8c3b083add84d08639cc36949c579aecba'
CREDIT = ('Matteo Ploner and Wubeshet Regasa, https://doi.org/10.17632/j3xjphrs7t.1, '
          'https://creativecommons.org/licenses/by/4.0/. Re-encoded actions and payoffs, '
          'new aggregate forecasts. Dr Brain weights credited in model.')
ACTIONS = {'A': 'C', 'B': 'D'}


def split(rows):
    people = defaultdict(dict)
    pairs = defaultdict(set)
    membership = {}
    for row in rows:
        person, session, pair = (row[k] for k in ('participant.code', 'session.code', 'group.id'))
        n = int(row['subsession.round_number'])
        check(person and session and pair and n in range(1, 11) and n not in people[person])
        check(membership.setdefault(person, (session, pair)) == (session, pair))
        pairs[pair].add(person)
        a, b = row['player.choice'], row['player.other_choice']
        check(a in ACTIONS and b in ACTIONS)
        people[person][n] = (ACTIONS[a], ACTIONS[b])
    for pair in pairs.values():
        check(len(pair) == 2)
        u, v = pair
        check(membership[u] == membership[v])
        check(len(people[u]) == len(people[v]) == 10)
        check(all(people[u][n] == people[v][n][::-1] for n in range(1, 11)))
    features, targets = [], []
    for person, history in people.items():
        session, pair = membership[person]
        item = dict(S=10/3, T=40/3, history=[[10/3, 40/3, *history[n]] for n in range(1, 10)])
        features.append(item)
        targets.append(dict(session=session, pair=pair, key=sha(encode(item)), y=int(history[10][0] == 'C')))
    return features, targets


def protocol():
    check(sha((DOCS/'learning-transfer-plan.md').read_bytes()) == PLAN)
    return dict(source=SOURCE, plan=PLAN, model=FROZEN, scripts=scripts(),
                runner=sha(Path(__file__).read_bytes()), scorer=sha(Path(scoring.__file__).read_bytes()))


def prepare(root, weights):
    check(sha(weights.read_bytes()) == FROZEN)
    source = (root/'DB.csv').read_bytes()
    check(sha(source) == SOURCE)
    features, targets = split(csv.DictReader(io.StringIO(source.decode('utf-8-sig'))))
    check(len(features) == 228 and len({t['session'] for t in targets}) == 12)
    blind = root/'blind'
    blind.mkdir(mode=0o700)
    save(blind/'model', read(weights, FROZEN))
    receipt = dict(protocol=protocol(), inputs=save(blind/'inputs', features),
                   labels=save(root/'outcomes', targets))
    return save(blind/'receipt', receipt)


def calculate(blind, key):
    manifest = read(blind/'receipt', key)
    check(manifest['protocol'] == protocol())
    inputs = read(blind/'inputs', manifest['inputs'])
    weights = read(blind/'model', FROZEN)
    check(len(inputs) == 228 and weights['scripts'] == scripts())
    return dict(receipt=key, results=[dict(key=sha(encode(item)), p=dict(probabilities(weights, item), half=.5))
                                      for item in inputs])


def score(root, key, forecast):
    blind = root/'blind'
    predictions = read(blind/'predictions', forecast)
    check(predictions == calculate(blind, key))
    manifest = read(blind/'receipt', key)
    labels = read(root/'outcomes', manifest['labels'])
    rows = predictions['results']
    check(all(row['key'] == t['key'] for row, t in zip(rows, labels, strict=True)))
    groups = {k: [row[k] for row in labels] for k in ('pair', 'session')}
    check(len(set(groups['pair'])) == 114 and len(set(groups['session'])) == 12)
    results = scoring.evaluate([row['p'] for row in rows], [t['y'] for t in labels], groups)
    return dict(**results, protocol=protocol(), forecast=forecast, receipt=key, credit=CREDIT)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'predict', 'score'))
    parser.add_argument('directory', type=Path)
    parser.add_argument('--weights', type=Path)
    parser.add_argument('--receipt')
    parser.add_argument('--forecast')
    args = parser.parse_args()
    root = args.directory
    if args.stage == 'prepare':
        print(prepare(root, args.weights))
    elif args.stage == 'predict':
        print(save(root/'predictions', calculate(root, args.receipt)))
    else:
        print(save(root/'score.json', score(root, args.receipt, args.forecast)))
