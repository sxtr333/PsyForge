"""Blind format sensitivity study on two additional archived starts."""
import argparse
from contextlib import closing
import json
from pathlib import Path

from psyforge.studio import studies
from tools import studio_final_turn as last, studio_coding_controls as coding
from tools.studio_final_turn import DOCS, CODES, MODEL, require, parse, encode, sha, save

PLAN = '2e69ea6be21d99d6302b22aafc1fc7d5604f83a48dd51c4f9dbf72abbf7e0cf3'
CASES = tuple(zip(last.OLD, (73012, 73031)))
MODES = ('A', 'Ar', 'C', 'Cr')
BLIND = DOCS / 'stability-blind.json'


def manifest():
    require(sha((DOCS / 'stability-plan.md').read_bytes()) == PLAN)
    return dict(plan=PLAN, model=MODEL, codes=list(CODES),
                sources={p.name: sha(p.read_bytes()) for p in
                         map(Path, (__file__, last.__file__, coding.__file__))})


def inputs():
    for name, seed in CASES:
        with closing(studies.open_study(DOCS.parents[2] / 'runs/studio/series', name)) as db:
            studies.integrity(db)
            run = json.loads(studies.recording(db, 'validation', seed))
        yield str(seed), last.inputs(run)


def order(mode):
    require(mode in MODES)
    return (*reversed(CODES[:-1]), CODES[-1]) if mode.endswith('r') else CODES


def request(mode, view):
    require(set(view) == {'ситуация', 'ранее', 'ответ'})
    choices = order(mode)
    body = coding.payload(mode[0], view['ответ'])
    if mode.startswith('A'):
        table = dict(enumerate(choices))
    else:
        table = list(choices)
        body['format']['properties']['code']['enum'] = table
    body['prompt'] = json.dumps(dict(коды=table, **view), sort_keys=True, ensure_ascii=False)
    return body


def decode(mode, raw):
    choices = order(mode)
    if mode.startswith('A'):
        require(type(raw) is int and raw in range(len(choices)))
        return choices[raw]
    require(raw in choices)
    return raw


def predict(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = dict(**manifest(), runtime=last.stamp())
    save(folder / 'config', identity)
    answers = {}
    for seed, (views, _) in inputs():
        answers[seed] = {}
        for index, key in enumerate(sorted(views), 1):
            row = {}
            for mode in MODES:
                body = request(mode, views[key])
                digest = sha(encode(body))
                cache = folder / digest
                if not cache.exists():
                    reply = last.local('generate', body)
                    require(reply.get('done') is True and reply.get('model') == MODEL
                            and reply.get('done_reason') == 'stop'
                            and 0 < reply.get('prompt_eval_count', 0) < 4000)
                    value = parse(reply['response'])
                    require(type(value) is dict and set(value) == {'code'})
                    decode(mode, value['code'])
                    save(cache, value['code'])
                raw = parse(cache.read_bytes())
                row[mode] = dict(prompt=digest, raw=raw, mark=decode(mode, raw))
            answers[seed][key] = row
            print(seed, index, '/', len(views), flush=True)
    require(identity == dict(**manifest(), runtime=last.stamp()))
    return dict(identity=identity, answers=answers)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=('predict', 'score'))
    parser.add_argument('--key')
    args = parser.parse_args()
    if args.stage == 'predict':
        require(not BLIND.exists())
        print(save(BLIND, predict(DOCS.parents[2] / 'runs/studio/reviews/stability-74301')))
    else:
        from tools.studio_stability_score import evaluate
        print(save(DOCS / 'stability-score.json', evaluate(parse(BLIND.read_bytes()), args.key)))
