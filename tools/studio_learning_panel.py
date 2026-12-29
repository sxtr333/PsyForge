"""Render only the verified aggregate reports and trained coefficients into Studio."""
import json
from pathlib import Path
import sys
from tools.studio_learning_inputs import DOCS, read, encode, sha

JS = Path('psyforge/studio/static/learning.js')
KEYS = {
    'fixed': 'd33a85724c85da85ef97f682a0ce888e367fce570bf1b060c2c43f6e1b68abdf',
    'model': '044f84026d91fcf8c87fefd807545b520dac121a0a0daa1f39fe176a7bf10461',
    'score': '6f048e8ef533f41339455ebc4007d4c7340ed4cc66b5e5b675f61e9d2d8c3bc0',
    'transfer': '75145b3a37701da2bbcb51f19885cd46e3e07bbd1194f1bcce9f73ddd4184c6b'
}


def reports():
    data = {key: read(DOCS/f'learning-{key}.json', value) for key, value in KEYS.items()}
    if data['score']['model'] != KEYS['model'] or data['transfer']['protocol']['model'] != data['model']['initial']:
        raise ValueError('Unmatched weights')
    return data


def check_panel(write=False):
    line = 'const data=' + encode(reports()).decode()
    original = JS.read_text()
    first, rest = original.split('\n', 1)
    if not first.startswith('const data='):
        raise ValueError('Missing data section')
    if write:
        JS.write_text(line+'\n'+rest)
    elif first != line:
        raise ValueError('Aggregate panel changed')


if __name__ == '__main__':
    check_panel(sys.argv[1:] == ['--write'])
