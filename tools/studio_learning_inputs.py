"""Keep training, outcomes and the restricted loopback-only 14B pass separate."""
import argparse
import csv
import io
import json
from pathlib import Path

from tools import studio_cooperation as old
from tools.studio_cooperation import check, encode, save, sha

DOCS = Path('docs/studio/v7')
PLAN = 'e709a40a7b36fbe4bc0459bd723297b5a8b5c132f43a299cffdee8a156f2df96'
MODEL = '7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6'


def read(path, key):
    data = path.read_bytes()
    check(sha(data) == key, 'Изменён файл ' + path.name)
    return json.loads(data)


def split(rows):
    visible, labels, info = old.extract(rows)
    histories = {}
    for row in rows:
        n = int(row['Round_number'])
        if 1 <= n <= 10:
            histories.setdefault(row['User_ID'], {})[n] = [
                int(row['S']), int(row['T']), row['Action'], row['Opponent_Action']]
    complete = [h for h in histories.values() if len(h) == 10 and all(all(x[2:]) for x in h.values())]
    train, blind, truth = [], [], []
    for h, label in zip(complete, labels, strict=True):
        s, t, a, _ = h[10]
        item = dict(S=s, T=t, history=[h[i] for i in range(1, 10)])
        check(sha(encode(item)) == label['key'] and int(a == 'C') == label['y'])
        if label['test']:
            blind.append(item)
            truth.append(label)
        else:
            train.append(dict(item=item, session=label['session'], y=label['y']))
    check(visible == blind and len(train) == 159 and len(blind) == 358)
    return train, blind, truth, info


def prepare(root):
    source = (root/'decisions.csv').read_bytes()
    check(sha(source) == old.SOURCE)
    train, blind, truth, counts = split(list(csv.DictReader(io.StringIO(source.decode()))))
    folder = root/'blind'
    folder.mkdir(mode=0o700)
    items = [r['item'] for r in train] + blind
    manifest = dict(source=old.SOURCE, plan=PLAN, counts=counts,
                    script=sha(Path(__file__).read_bytes()), training=save(root/'training', train),
                    inputs=save(folder/'inputs', items), outcomes=save(root/'outcomes', truth))
    return save(folder/'receipt', manifest)


def verify(folder, key):
    manifest = read(folder/'receipt', key)
    check(manifest['source'] == old.SOURCE and manifest['plan'] == PLAN and
          manifest['script'] == sha(Path(__file__).read_bytes()))
    items = read(folder/'inputs', manifest['inputs'])
    check(len(items) == 517)
    for item in items:
        check(set(item) == {'S', 'T', 'history'} and len(item['history']) == 9)
        check(all(type(item[k]) is int for k in ('S', 'T')))
        for s, t, a, b in item['history']:
            check(type(s) is type(t) is int and a in ('C', 'D') and b in ('C', 'D'))
    return manifest, items


def infer(folder, key, api=old.local):
    _, items = verify(folder, key)
    settings = old.config(api)
    check(settings['model_digest'] == MODEL)
    settings.update(protocol=PLAN, prompt=old.PROMPT)
    settings['body']['options']['seed'] = 73045
    results = []
    for i, item in enumerate(items):
        body = dict(settings['body'], prompt=old.PROMPT + encode(item).decode())
        path = folder/sha(encode([body, settings]))
        if not path.exists():
            reply = api('generate', body)
            check(0 < reply['prompt_eval_count'] < 4000)
            save(path, old.probability(reply))
        p = json.loads(path.read_bytes())
        check(type(p) in (int, float) and 0 <= p <= 1)
        results.append(dict(key=sha(encode(item)), p=p))
        if i % 50 == 0:
            print(i+1, flush=True)
    check(old.config(api)['model_digest'] == MODEL)
    return save(folder/'qwen', dict(receipt=key, settings=settings, predictions=results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'infer'))
    parser.add_argument('directory', type=Path)
    parser.add_argument('--key')
    args = parser.parse_args()
    check(sha((DOCS/'learning-plan.md').read_bytes()) == PLAN)
    print(prepare(args.directory) if args.stage == 'prepare' else infer(args.directory, args.key))
