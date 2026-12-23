"""Generate offline observation forms on the custodian's machine before sealing."""
import argparse
import os
from pathlib import Path
import secrets

from tools import studio_holdout as h
from tools.studio_trajectories import ACTIONS, fields, require, token

SKIP = 'Недостаточно данных'
ROLES = ('first', 'second', 'adjudication')
FORM = Path(__file__).with_name('studio_raters.html')


def snapshot(root):
    data = h.read(root / 'input.json')
    design = h.read(root / 'design.json')
    docs = h.documents(root)
    fields(design, 'mode development test synthetic')
    h.check_input(data, design['mode'])
    require(type(design['synthetic']) is bool)
    for k in ('development', 'test'):
        require(type(design[k]) is int and design[k] == len(data[k]))
    require(all(data[k] == docs[k] for k in docs if k != 'protocol'))
    evidence = h.read(root / 'evidence.json')
    require(type(evidence) is dict and set(evidence) == {r['id'] for r in data['test']})
    require(all(type(s) is str and 0 < len(s.strip()) <= 4000 for s in evidence.values()))
    book = (root / 'codebook.txt').read_bytes()
    require(h.sha(book) == docs['codebook'])
    cases = {r['id']: dict(event=r['event'], observation=evidence[r['id']]) for r in data['test']}
    stamp = h.digest([data, design, docs, evidence, h.sha(FORM.read_bytes()), list(ACTIONS), SKIP,
                      h.sha(Path(__file__).read_bytes())])
    return stamp, book.decode('utf-8'), cases


def packet(rater, ids):
    keys = sorted(ids)
    secrets.SystemRandom().shuffle(keys)
    return dict(rater=rater, ticket=secrets.token_hex(16),
                items=[[secrets.token_hex(16), k] for k in keys])


def material(job, book, cases):
    # The private mapping, observer names and other observers' marks stay here.
    return dict(ticket=job['ticket'], book=book, choices=[*ACTIONS, SKIP],
                rows=[dict(key=alias, **cases[k]) for alias, k in job['items']])


def render(job, book, cases):
    payload = h.encode(material(job, book, cases)).replace(b'<', b'\\u003c')
    return FORM.read_bytes().replace(b'__PACKET__', payload)


def publish(root, role, job, book, cases):
    page = render(job, book, cases)
    path = root / (role + '.html')
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as f:
        f.write(page)


def prepare(root, raters):
    require(len(raters) == 3 and len({token(r).casefold() for r in raters}) == 3,
            'Нужны три разных псевдонима')
    stamp, book, cases = snapshot(root)
    names = ['assignments.json', 'review.json', 'labels.json', 'receipt.json', 'forecast.json']
    names += [r + ext for r in ROLES for ext in ('.html', '.json')]
    require(not any((root / n).exists() for n in names), 'Для новой разметки нужна отдельная папка')
    jobs = {k: packet(r, cases) for k, r in zip(ROLES[:2], raters[:2])}
    key = h.write(root / 'assignments.json', dict(snapshot=stamp, jobs=jobs, third=raters[2]))
    for role, job in jobs.items():
        publish(root, role, job, book, cases)
    return key


def collect(root, role, job, book, cases):
    require((root / (role + '.html')).read_bytes() == render(job, book, cases), 'Форма изменилась')
    reply = h.read(root / (role + '.json'))
    fields(reply, 'ticket answers')
    answers = reply['answers']
    require(reply['ticket'] == job['ticket'], 'Ответ получен для другой формы')
    require(type(answers) is dict and set(answers) == {alias for alias, _ in job['items']},
            'Нужны все ответы без дополнительных строк')
    require(SKIP not in answers.values(), 'Есть воздержания. Расчёт с пропусками не допускается')
    require(all(v in ACTIONS for v in answers.values()))
    return dict(rater=job['rater'], actions={k: answers[alias] for alias, k in job['items']})


def primary(root, key):
    state = h.read(root / 'assignments.json')
    require(h.digest(state) == key, 'Назначения изменились')
    stamp, book, cases = snapshot(root)
    require(stamp == state['snapshot'], 'Изменились материалы или версия инструмента')
    labels = {role: collect(root, role, job, book, cases) for role, job in state['jobs'].items()}
    conflicts = {k for k in cases if labels['first']['actions'][k] != labels['second']['actions'][k]}
    return labels, conflicts, book, cases, state['third']


def adjudicate(root, key):
    labels, conflicts, book, cases, third = primary(root, key)
    job = packet(third, conflicts)
    review = dict(key=key, primary=h.digest(labels), job=job, conflicts=len(conflicts), n=len(cases))
    if conflicts:
        publish(root, ROLES[2], job, book, cases)
    return h.write(root / 'review.json', review)


def finish(root, key, review_key):
    labels, conflicts, book, cases, third = primary(root, key)
    review = h.read(root / 'review.json')
    require(h.digest(review) == review_key and review['key'] == key, 'Другая проверка разногласий')
    require(h.digest(labels) == review['primary'], 'Первые оценки изменились')
    job = review['job']
    require(job['rater'] == third and {k for _, k in job['items']} == conflicts)
    if conflicts:
        labels[ROLES[2]] = collect(root, ROLES[2], job, book, cases)
    else:
        require(not (root / 'adjudication.json').exists())
        labels[ROLES[2]] = dict(rater=third, actions={})
    h.basic.check_labels(labels, cases)
    return h.write(root / 'labels.json', labels)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest='stage', required=True)
    for stage in ('prepare', 'adjudicate', 'finish'):
        cmd = steps.add_parser(stage)
        cmd.add_argument('folder', type=Path)
        if stage == 'prepare':
            cmd.add_argument('--raters', nargs=3, required=True)
        else:
            cmd.add_argument('--key', required=True)
        if stage == 'finish':
            cmd.add_argument('--review', required=True)
    args = parser.parse_args()
    if args.stage == 'prepare':
        print(prepare(args.folder, args.raters))
    elif args.stage == 'adjudicate':
        print(adjudicate(args.folder, args.key))
    else:
        print(finish(args.folder, args.key, args.review))
