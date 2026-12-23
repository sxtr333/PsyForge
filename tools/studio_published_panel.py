"""Synchronize the offline research panel with checked artifacts."""
import json
from pathlib import Path
import re
from tools import studio_published as study

JS = Path(__file__).resolve().parents[1] / 'psyforge/studio/static/research.js'
PATTERN = r'(?m)^const publishedData=.*$'


def data():
    report = study.parse((study.DOCS / 'cases-score.json').read_bytes())
    blind = study.parse((study.DOCS / 'cases-blind.json').read_bytes())
    study.require(study.score(blind, report['blind']) == report)
    people = study.parse(study.fixed('cases-observed.json', study.LABELS))
    study.require(all(p['url'].startswith('https://doi.org/10.') for p in people))
    followup = study.parse(study.fixed('cases-followup.json',
                            '449b9d74adc262522fdaeebce280ea54ca9deb961efa2ac847b1558bb7596c07'))
    return dict(followup=followup, people=people, inputs=study.inputs(), actions=list(study.ACTIONS),
                report=report, identity=blind['identity'])


def generated(source):
    raw = json.dumps(data(), ensure_ascii=False, separators=(',', ':'))
    text, count = re.subn(PATTERN, lambda m: 'const publishedData=' + raw, source)
    study.require(count == 1)
    return text


if __name__ == '__main__':
    source = JS.read_text()
    result = generated(source)
    if source != result:
        JS.write_text(result)
