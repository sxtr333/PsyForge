"""Publish the archived second readings next to the correct terminal utterance."""
import json
import re
from tools import studio_stop_reader as reader

DOCS=reader.DOCS
ROOT=DOCS.parents[2]
JS=ROOT/'psyforge/studio/static/course7.js'


def data():
    report=json.loads((DOCS/'stop-reader-score.json').read_bytes())
    answers=json.loads((DOCS/'stop-reader-blind.json').read_bytes())
    reader.require(reader.score(answers,report['predictions'])==report)
    name=json.loads((DOCS/'long-course.json').read_bytes())['record']
    run=json.loads((ROOT/'runs/studio'/(name+'.json')).read_bytes())
    readings={}
    for item in report['recorded']:
        event=run['branches'][item['branch']]['episodes'][item['episode']-1]
        f=event['frames'][item['frame']-1]
        reader.require(f==event['frames'][-1])
        readings[f['draw']]=dict(text=f['line'],decisions=item['judgments'])
    return dict(record=name,readings=readings)


def generated(source):
    raw=json.dumps(data(),ensure_ascii=False,separators=(',',':'))
    text,n=re.subn(r'(?m)^const stopReadings=.*$',lambda m:'const stopReadings='+raw,source)
    reader.require(n==1)
    return text


if __name__=='__main__':
    source=JS.read_text()
    result=generated(source)
    if result!=source:
        JS.write_text(result)
