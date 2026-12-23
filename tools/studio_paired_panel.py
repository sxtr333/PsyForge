"""Rebuild aggregate panels and four distinct public game prompts, without person-level rows."""
import json
from itertools import product
from pathlib import Path
import re
import sys
from tools import studio_paired_choice as a, studio_paired_repeat as b
from tools.studio_holdout import digest,sha,read,write,require
from tools.studio_paired_score import empirical

DOCS=a.DOCS
JS=DOCS.parents[2]/'psyforge/studio/static/research.js'
HASHES={'choice':'9f8d2c9b28c42317894c79705849ff186227599d45ef9d9853aa9ea501727545',
        'repeat':'9bddf2b50df453d5727c77d686334320036381a4017c86e5aaec14f7b49133bd'}


def reports():
    results={}
    for k,key in HASHES.items():
        report=read(DOCS/('paired-'+k+'.json'))
        require(digest(report)==key)
        results[k]=report
    return results


def scenarios(root):
    data=reports()
    totals={}
    for name in HASHES:
        first=name=='choice'
        directory='blind' if first else 'repeat'
        record=read(root/directory/'forecast.json')
        outcome=read(root/('sealed.json' if first else 'outcomes.json'))
        stamp=data[name]['stamp']
        require(digest(record)==stamp['forecast'] and digest(outcome)==stamp['manifest']['sealed'])
        cfg=record['settings']
        rows=[]
        for own,other in product((0,1),repeat=2):
            model=a if first else b
            v=dict(own=model.ACTIONS[own],partner=model.ACTIONS[other])
            if first:
                request=a.body(cfg,dict(v,ratings=dict.fromkeys(a.MOODS,1)),False)
                require('ratings"' not in request['prompt'])
                key=digest([cfg,request])
            else:
                key=digest(v)
            p=record['answers'][key]
            pred=empirical(outcome['training'],own,other)
            rows.append(dict(self=own,partner=other,personal=pred['own'],joint=pred['joint'],
                             qwen=p,mix=.75*pred['joint']+.25*p))
        totals[name]=rows
    return totals


def generated(src):
    transfer=read(DOCS/'paired-transfer.json')
    scenarios=read(DOCS/'paired-scenarios.json')
    require(digest(transfer)=='a45ea9121c70767d31bd4997f053aed07d979c7c51b444838dba205c92408214')
    require(digest(scenarios)==transfer['scenarios'])
    value=dict(reports=reports(),scenarios=scenarios,transfer=transfer)
    encoded=json.dumps(value,ensure_ascii=False,separators=(',',':'))
    result,n=re.subn(r'(?m)^const pairedData=.*$',lambda _:'const pairedData='+encoded,src)
    require(n==1)
    return result


if __name__=='__main__':
    dest=DOCS/'paired-scenarios.json'
    if len(sys.argv)>1:
        rows=scenarios(Path(sys.argv[1]))
        if dest.exists():
            require(read(dest)==rows)
        else:
            print(write(dest,rows))
    src=JS.read_text()
    target=generated(src)
    if src!=target:
        JS.write_text(target)
