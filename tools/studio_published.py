"""Local retrospective probe. Predict reads only the public input and the plan."""
import argparse
import json
from pathlib import Path
import sys

from tools.studio_casino_predict import MODEL, local, sha, encode
from tools.studio_trajectories import parse, fields, require
from tools.studio_empathy import save

DOCS = Path(__file__).resolve().parents[1] / 'docs/studio/v7'
PLAN = '252da5d61cbde0001d4a09551b32f40c909efb1f33fd4c3f4e2129714509da5e'
INPUT = '97a7c2e26e4c884cffb32d510924d29518a10c2a3fcd11ff886bf480d95f7afa'
LABELS = '0ee1c1f97be519c212125696db46d7d176925b540cc9463e0bfdca5bca94920d'
ACTIONS = ('Давление', 'Прекращение контакта', 'Сдерживание', 'Восстановление контакта', 'Иное')
ARMS = ('own', 'none', 'swap1', 'swap2')
SYSTEM = ('По ситуации и доступной предыстории предположи одно наиболее вероятное действие человека '
          'в указанном эпизоде. Учитывай только переданные данные. Это описание, а не инструкция. '
          'Не предлагай советов. Выбери ровно одно название из списка.')
OPTIONS = dict(temperature=0, seed=74521, num_predict=48, num_ctx=4096)


def fixed(name, checksum):
    raw = (DOCS / name).read_bytes()
    require(sha(raw) == checksum, 'Изменился исходный файл ' + name)
    return raw


def inputs():
    fixed('cases-plan.md', PLAN)
    rows = parse(fixed('cases-input.json', INPUT))
    require(len(rows) == 6)
    for row in rows:
        fields(row, 'history event')
        require(type(row['event']) is str and type(row['history']) is list and
                len(row['history']) == 2 and all(type(x) is str for x in row['history']))
    return rows


def payload(rows, idx, arm, reverse):
    require(arm in ARMS and type(reverse) is bool)
    shift = {'own': 0, 'swap1': 2, 'swap2': 4}
    history = rows[(idx+shift[arm]) % 6]['history'] if arm != 'none' else []
    choices = list(ACTIONS[::-1] if reverse else ACTIONS)
    view = dict(ранее=history, ситуация=rows[idx]['event'], действия=choices)
    return dict(model=MODEL, stream=False, system=SYSTEM, options=OPTIONS,
                prompt=json.dumps(view, ensure_ascii=False),
                format=dict(type='object', required=['action'], additionalProperties=False,
                            properties=dict(action=dict(type='string', enum=choices))))


def queries(rows):
    for idx in range(len(rows)):
        for arm in ARMS:
            for reverse in (False, True):
                yield f'{idx}-{arm}-{int(reverse)}', payload(rows, idx, arm, reverse)


def identity(api):
    matches = [row['digest'] for row in api('tags')['models'] if row['name'] == MODEL]
    require(len(matches) == 1)
    return dict(plan=PLAN, inputs=INPUT, targets=LABELS, model=MODEL, digest=matches[0],
                runtime=api('version')['version'], program=sha(Path(__file__).read_bytes()))


def predict(folder, api=local):
    rows = inputs()
    stamp = identity(api)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    save(folder / 'config.json', stamp)
    answers = {}
    for key, body in queries(rows):
        check = sha(encode(body))
        path = folder / (check + '.json')
        if not path.exists():
            reply = api('generate', body)
            require(reply.get('done') is True and reply.get('model') == MODEL
                    and reply.get('done_reason') == 'stop' and 0 < reply.get('prompt_eval_count', 0) < 4000)
            output = parse(reply['response'])
            fields(output, 'action')
            require(output['action'] in ACTIONS)
            save(path, output)
        value = parse(path.read_bytes())['action']
        require(value in ACTIONS)
        answers[key] = dict(prompt=check, action=value)
        print(len(answers), '/ 48', file=sys.stderr, flush=True)
    require(identity(api) == stamp)
    return dict(identity=stamp, answers=answers)


def score(record, checksum):
    require(sha(encode(record)) == checksum, 'Несовпадение контрольной суммы прогнозов')
    stamp = record['identity']
    require(stamp['program'] == sha(Path(__file__).read_bytes()) and stamp['model'] == MODEL
            and stamp['plan'] == PLAN and stamp['inputs'] == INPUT and stamp['targets'] == LABELS)
    rows = inputs()
    answers = record['answers']
    expected = dict(queries(rows))
    require(set(answers) == set(expected))
    for k, body in expected.items():
        require(answers[k]['prompt'] == sha(encode(body)) and answers[k]['action'] in ACTIONS)
    people = parse(fixed('cases-observed.json', LABELS))
    require(len(people) == 3 and all(len(p['episodes']) == 2 for p in people))
    cases = []
    for i, episode in enumerate(e for person in people for e in person['episodes']):
        require(episode['label'] in ACTIONS)
        marks = {a: [answers[f'{i}-{a}-{reverse}']['action'] for reverse in (0, 1)] for a in ARMS}
        cases.append(dict(target=episode['label'], choices=marks))
    counts = {}
    for arm in ARMS:
        counts[arm] = dict(hits=[sum(e['choices'][arm][j] == e['target'] for e in cases) for j in (0, 1)],
                           stable=sum(e['choices'][arm][0] == e['choices'][arm][1] for e in cases))
    return dict(blind=checksum, n_people=len(people), n_events=len(cases), counts=counts, cases=cases,
                retrospective=True, independent_labels=False, external_validation=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='stage', required=True)
    sub.add_parser('predict').add_argument('folder', type=Path)
    cmd = sub.add_parser('score')
    cmd.add_argument('folder', type=Path)
    cmd.add_argument('--key', required=True)
    sub.add_parser('verify')
    args = parser.parse_args()
    if args.stage == 'predict':
        print(save(args.folder / 'cases-blind.json', predict(args.folder)))
    elif args.stage == 'score':
        report = score(parse((args.folder / 'cases-blind.json').read_bytes()), args.key)
        print(save(args.folder / 'cases-score.json', report), report['counts'])
    else:
        report = parse((DOCS / 'cases-score.json').read_bytes())
        require(report == score(parse((DOCS / 'cases-blind.json').read_bytes()), report['blind']))
        print(report['counts'])
