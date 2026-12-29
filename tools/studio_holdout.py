"""Holdout CLI. Keep the published scoring engine byte-identical for offline replay."""
import argparse
from pathlib import Path
import secrets
import stat
import sys

from tools._engine import studio_holdout as engine
from tools._engine.studio_holdout import (
    ACTIONS, DOCS, ENGINES, VERSION, basic, panel, check_input, check_receipt,
    digest, documents, encode, fields, hex64, offline_api, parse, read,
    receipt, require, score, sha, sources, write,
)

INPUT = {'input.json', 'receipt.json'}
ERROR = 'Проверьте состав папки оператора. Запрещены лишние файлы, ссылки и изменения входов.'


def check_visible(data, mode):
    """Inspect only the fields a model can see, without loading private outcomes."""
    from tools import studio_screen as screen

    check_input(data, mode)
    screen.change.check_rows(data)
    for part in ('development', 'test'):
        for index, row in enumerate(data[part], 1):
            for location, text in screen.fields(row):
                reasons = screen.flags(text)
                require(not reasons,
                        f'Остановлено до обращения к модели. {part} №{index}, {location}, '
                        f'{", ".join(reasons)}. Передайте номер хранителю для сверки.')


def register(data, public, checksum, api):
    check_receipt(data, public, checksum)
    check_visible(data, public['design']['mode'])
    return engine.register(data, public, checksum, api)


def predict(data, public, checksum, plan, registration, api):
    check_receipt(data, public, checksum)
    check_visible(data, public['design']['mode'])
    return engine.predict(data, public, checksum, plan, registration, api)


def _identity(path):
    info = path.lstat()
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class OperatorFiles:
    """Read only the expected inputs and refuse a stale or contaminated handoff."""

    def __init__(self, root, names):
        self.root = root
        self.names = frozenset(names)
        self.initial = self._snapshot()
        self.files = self.initial[1]

    def _layout(self):
        directory = _identity(self.root)
        require(stat.S_ISDIR(directory[2]), ERROR)
        require({p.name for p in self.root.iterdir()} == self.names, ERROR)
        entries = {name:_identity(self.root/name) for name in self.names}
        require(all(stat.S_ISREG(meta[2]) and meta[3] == 1 for meta in entries.values()), ERROR)
        return directory, entries

    def _snapshot(self):
        before = self._layout()
        raw = {name:(self.root/name).read_bytes() for name in self.names}
        require(before == self._layout(), ERROR)
        return before, raw

    def load(self, stem, checksum=None):
        obj = parse(self.files[stem+'.json'])
        if checksum is not None:
            require(digest(obj) == checksum, ERROR)
        return obj

    def save(self, name, value):
        require(self.initial == self._snapshot(), ERROR)
        return write(self.root/name,value)


def operator(root, stage, checksum, registration=None, memory=None, api=None):
    from tools import studio_memory_control as controls

    require(stage in ('register','predict','lock'))
    require(memory is None or stage == 'predict')
    names = INPUT.copy()
    if stage != 'register':
        names.add('plan.json')
    if memory is not None:
        names.add('memory-lock.json')
    inputs = OperatorFiles(root, names)
    data = inputs.load('input')
    public = inputs.load('receipt')
    api = basic.local if api is None else api
    if stage == 'register':
        name, result = 'plan.json', register(data,public,checksum,api)
    else:
        plan = inputs.load('plan')
        if stage == 'lock' or memory is not None:
            proof = controls.lock(data,public,checksum,plan,registration)
            if stage == 'lock':
                name, result = 'memory-lock.json', proof
            else:
                require(digest(proof) == memory == digest(inputs.load('memory-lock')),
                        'Неверная квитанция контроля памяти')
        if stage == 'predict':
            result = predict(data,public,checksum,plan,registration,api)
            name = 'forecast.json'
    return inputs.save(name,result)


def seal(root):
    """Check available evidence on the custodian machine before issuing a receipt."""
    from tools import studio_screen as screen

    data = read(root/'input.json')
    design = read(root/'design.json')
    check_visible(data, design['mode'])
    evidence = root/'evidence.json'
    if evidence.exists() or evidence.is_symlink():
        require(evidence.is_file() and not evidence.is_symlink(), 'Проверьте файл наблюдений')
        observations = read(evidence)
        require(isinstance(observations,dict) and set(observations)=={row['id'] for row in data['test']}
                and all(isinstance(v,str) and v.strip() and len(v)<=4000 for v in observations.values()),
                'Проверьте полноту наблюдений')
        require(not screen.screen(data, observations),
                'Передача остановлена. Хранителю нужно проверить тексты командой studio_screen scan.')
    nonce = secrets.token_hex(32)
    public = receipt(data,read(root/'labels.json'),documents(root),design,nonce)
    require(not (root/'receipt.json').exists(),'Квитанция уже создана')
    write(root/'private.json',dict(nonce=nonce))
    return write(root/'receipt.json',public)


def main():
    if len(sys.argv)>1 and sys.argv[1] == 'score':
        return engine.main()
    parser = argparse.ArgumentParser(description=__doc__,epilog='У хранителя доступны команды seal и score.')
    stages = parser.add_subparsers(dest='stage',required=True)
    stages.add_parser('seal').add_argument('root',type=Path)
    for name in ('register','predict','lock'):
        p = stages.add_parser(name)
        p.add_argument('root',type=Path)
        p.add_argument('--receipt',dest='checksum',required=True)
        if name != 'register':
            p.add_argument('--registration',required=True)
        if name == 'predict':
            p.add_argument('--memory')
    args = parser.parse_args()
    return seal(args.root) if args.stage=='seal' else operator(**vars(args))


if __name__=='__main__':
    print(main())
