"""Recount Studio 7 and 8 validation events from raw dialogue codes and state."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import subprocess
from psyforge.studio import studies
from tools.studio_empathy_report import OLD, NEW
from tools.studio_empathy import save

ROOT=Path(__file__).resolve().parents[1]
SCRIPT="""
import {observations} from './psyforge/studio/static/observations.js'
import {readFileSync} from 'node:fs'
const records=JSON.parse(readFileSync(0,'utf-8'))
const reports=records.map(list=>observations(list,list.length-1))
process.stdout.write(JSON.stringify(reports))
"""


def counts(es,i):
    e=es[i]
    earlier=es[:i]
    similar=[x['exchange'][0]['code'] for x in earlier if x['who']==e['who'] and x['anchor']==e['anchor']]
    first=e['exchange'][0]['code']
    last=e['exchange'][-2]['code']
    level=es[0]['before']['rejection']
    before=e['before']['rejection']-level
    after=e['after']['rejection']-level
    return dict(
        recovery=e['interval']['immediate']>e['after']['stress'],
        rethink=first!=last if len(e['exchange'])==4 else None,
        past=any(m['evidence'] is not None for m in e['memories']) if e['memories'] else None,
        parents=last==7 if e['who'] in ('Мать','Отец') else None,
        responsibility=last==4,empathy=last==7,
        refusal=first==1 if e['exposure'] in (3,9) else None,
        impulse=first==2 if e['inner']['threat']>=e['inner']['initiative'] else None,
        boundaries=first==1 if e['exposure'] in (2,4) else None,
        relations=e['trust'][0]<e['trust'][1] if any(x['who']==e['who'] for x in earlier) else None,
        persist=similar[-1]==first if len(similar)>=2 and similar[-2]!=similar[-1] else None,
        belief=before*after<=0 if before else None,
        risk=e['trust'][0]>e['trust'][1] and e['before']['stress']<e['after']['stress'])


def check(groups):
    output=subprocess.run(['node','--input-type=module','-e',SCRIPT],input=json.dumps(groups,ensure_ascii=False),
                          capture_output=True,text=True,cwd=ROOT,check=True)
    stats=Counter()
    for events,result in zip(groups,json.loads(output.stdout),strict=True):
        expected=[counts(events,i) for i in range(len(events))]
        if [r['signals'] for r in result['rows']]!=expected or set(expected[0])!=set(result['summary']):
            raise ValueError('Оценки эпизодов различаются')
        for metric,summary in result['summary'].items():
            for phase,actual in zip(['all','до','курс','после'],summary,strict=True):
                values=[marks[metric] for e,marks in zip(events,expected,strict=True)
                        if (phase=='all' or phase==e['phase']) and marks[metric] is not None]
                if actual!=dict(phase=phase,n=len(values),hits=sum(values)):
                    raise ValueError('Сводка не совпадает с записями')
                if phase=='all':
                    stats[metric+'.n']+=len(values)
                    stats[metric+'.hits']+=sum(values)
        for e in events:
            stats['events']+=1
            first=e['exchange'][0]['code']
            last=e['exchange'][-2]['code']
            stats['different']+=first!=last
            stats['different_skill']+=first!=last and bool({first,last}&{0,2,4,5,6,7})
    return dict(stats)


def audit():
    totals={}
    for name in (*OLD,NEW):
        groups=[]
        with closing(studies.open_study(ROOT/'runs/studio/series',name)) as db:
            studies.integrity(db)
            for part,seed,_ in studies.manifest(db)['indices']:
                if part=='validation':
                    record=json.loads(studies.recording(db,part,seed))
                    groups.extend(b['episodes'] for b in record['branches'])
        totals[name]=check(groups)
    return totals


if __name__=='__main__':
    report=audit()
    print(save(ROOT/'docs/studio/v7/observations.json',report))
    for k,v in report.items():
        print(k,v['events'],v['different'],v['different_skill'])
