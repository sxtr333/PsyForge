"""Audit visit graphs from recorded schedules, and replay a single v8 experiment."""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from psyforge.studio import studies, actors, replay, mind, course_audit, course
from tools.studio_empathy import save
from tools.studio_observation_audit import check

ROOT=Path(__file__).resolve().parents[1]
DOCS=ROOT/'docs/studio/v7'
SCRIPT="""
import {curvesFor, curveSummary} from './psyforge/studio/static/workspace.js'
import {readFileSync} from 'node:fs'
const records=JSON.parse(readFileSync(0,'utf-8')).map(r=>curvesFor(r,'stress'))
process.stdout.write(JSON.stringify({records,summary:curveSummary(records)}))
"""


def visits(run):
    p=run['plan']
    dates=list(range(p['baseline'],run['count']-p['followup'],p['cadence']))
    if not dates or len(run['branches'])!=8:
        raise ValueError('Нет полного сравнения')
    for i,b in enumerate(run['branches']):
        actual=[j for j,e in enumerate(b['episodes']) if e['frames']]
        if actual!=(dates if i<7 else []):
            raise ValueError('Расписание нарушено')
    stages=[(dates[0]-1,'До' if dates[0] else 'Старт')]
    stages.extend((d,'№'+str(i+1)) for i,d in enumerate(dates))
    if p['followup']:
        stages.append((run['count']-1,'После'))
    points=[]
    for i,label in stages:
        es=[b['episodes'][max(i,0)] for b in run['branches']]
        values=[e['before' if i<0 else 'after']['stress'] for e in es]
        points.append(dict(episode=i+1 if i>=0 else None,label=label,
                           day=es[-1]['date'] if i>=0 else None,values=values[:-1],control=values[-1]))
    return dict(seed=run['seed'],points=points)


def slim(run):
    def event(e):
        return dict(date=e['date'],event=e['event'],phase=e['phase'],frames=[1] if e['frames'] else [],
                    before=dict(stress=e['before']['stress']),after=dict(stress=e['after']['stress']))
    return dict(seed=run['seed'],plan=run['plan'],count=run['count'],branches=[dict(episodes=list(map(event,b['episodes']))) for b in run['branches']])


def paired(records):
    n=len(records)
    if not n or len({r['seed'] for r in records})!=n:
        raise ValueError('Пустая серия или повтор старта')
    points=[]
    for group in zip(*(r['points'] for r in records),strict=True):
        if len({(p['episode'],p['label']) for p in group})!=1:
            raise ValueError('Разные этапы')
        controls=[p['control'] for p in group]
        arms=[]
        for values in zip(*(p['values'] for p in group),strict=True):
            ds=[a-b for a,b in zip(values,controls,strict=True)]
            arms.append(dict(mean=sum(values)/n,delta=sum(ds)/n,min=min(ds),max=max(ds),
                             lower=sum(v<0 for v in ds),equal=ds.count(0),higher=sum(v>0 for v in ds)))
        points.append(dict(label=group[0]['label'],episode=group[0]['episode'],base=sum(controls)/n,arms=arms))
    return points


def verify(runs):
    records=list(map(visits,runs))
    summary=paired(records)
    output=subprocess.run(['node','--input-type=module','-e',SCRIPT],input=json.dumps(runs),
                          cwd=ROOT,check=True,text=True,capture_output=True)
    if json.loads(output.stdout)!=dict(records=records,summary=summary):
        raise ValueError('График не соответствует данным')
    return dict(starts=len(runs),first=records[0]['seed'],last=records[-1]['seed'],summary=summary)


def archive():
    reports={}
    for name in ('series-1','series-2','series-8','rules-1','rules-2','../v5/series','../v6/series'):
        key=json.loads((DOCS/(name+'.json')).read_bytes())['id']
        with closing(studies.open_study(ROOT/'runs/studio/series',key)) as db:
            integrity=studies.integrity(db)
            m=studies.manifest(db)
            ids=sorted(seed for part,seed,_ in m['indices'] if part=='validation')
            neutral=sorted(seed for part,seed,_ in m['indices'] if part=='neutral')
            if ids!=neutral or ids!=list(range(m['first'],m['first']+m['params']['repeats'])):
                raise ValueError('Не все проверочные старты имеют контроль')
            group=[slim(json.loads(studies.recording(db,'validation',s))) for s in ids]
            reports[key]=dict(events=integrity['events'],neutral=len(neutral),version=m['version'],
                              names=m['methods'],model=m.get('model'),**verify(group))
    return reports


def reproduce(run):
    actor=actors.Interview(':memory:',run['model'],run['model_digest'])
    actor.original_stops=run.get('sources',{}).get('course.py')==course.ORIGINAL_V8 or (
        'sources' not in run and run['version']==8 and all('stop_policy' not in e['session']
        for b in run['branches'] for e in b['episodes'] if e['frames']))
    with closing(actor.db) as store:
        for b in run['branches']:
            for e in b['episodes']:
                for frame in e['frames']+e['exchange']:
                    if frame.get('voice')!='Ollama':
                        continue
                    key=frame['draw']
                    answer={k:frame[k] for k in replay.ANSWER_KEYS}
                    if 'empathy' in frame:
                        answer['role']=frame['empathy']['alias']
                    data=actors.canonical(answer)
                    stamp=actors.sha(key+data)
                    old=store.execute('SELECT stamp FROM choices WHERE key=?',(key,)).fetchone()
                    if old and old[0]!=stamp:
                        raise ValueError('Изменён ответ')
                    store.execute('INSERT OR IGNORE INTO choices VALUES (?,?,?)',(key,data,stamp))
        n=store.execute('SELECT count(*) FROM choices').fetchone()[0]
        actor.db=replay.Lookup(store)
        actor.ready=True
        other=mind.matched_lives(actor,run['seed'],run['count'],run['variant'],combination=run['combination'],
                                 enable_transfer=run['transfer'],**run['plan'])
        if actor.created or studies.raw(other)!=studies.raw({k:run[k] for k in other}):
            raise ValueError('Повтор не совпал с опытом')
        return dict(unique=n,reused=actor.reused,created=actor.created)


def long_course(path):
    raw=path.read_bytes()
    run=json.loads(raw)
    if (run['seed']!=74520 or run['version']!=8 or run['count']!=20 or not run['transfer'] or
            run['plan']!=dict(baseline=2,followup=2,cadence=2) or run['model']!='qwen2.5:14b-instruct'):
        raise ValueError('Другой опыт')
    studies.verify_run(run)
    replayed=reproduce(run)
    expected={**studies.sources(True),'course.py':course.ORIGINAL_V8}
    if (sha256(raw).hexdigest()!='110c2e552d6e4ad4187d5f98fb7b56ffd57e92376bc20f684efd4f4a146e2ff8'
            or replayed['unique']!=run['unique_draws'] or run['sources']!=expected
            or path.stem!=run['id']):
        raise ValueError('Изменились версия, имя или число ответов')
    groups=[b['episodes'] for b in run['branches']]
    control=groups[-1]
    result=[]
    for i,es in enumerate(groups):
        meetings=list(course_audit.check_course(es))
        if len(meetings)!=(8 if i<7 else 0):
            raise ValueError('Неполный курс')
        endings=Counter(course_audit.ending(e) for _,e,_ in meetings)
        different=[j+1 for j,e in enumerate(es) if e['action']!=control[j]['action']]
        result.append(dict(name=run['branches'][i]['name'],visits=len(meetings),endings=dict(endings),
                           stops=sum(e['session']['outcome'].startswith('Остановка') for _,e,_ in meetings),
                           different=different,followup=[dict(stress=e['after']['stress'],action=e['action'])
                                                        for e in es if e['phase']=='после']))
    return dict(record=path.stem,sha256=sha256(raw).hexdigest(),model=run['model'],digest=run['model_digest'],
                replay=replayed,branches=result,observations=check(groups),**verify([slim(run)]))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',type=Path)
    record=parser.parse_args().record
    if record:
        result=long_course(record)
        print(save(DOCS/'long-course.json',result),result['replay'])
    else:
        results=archive()
        print(save(DOCS/'curves.json',results))
        for key,row in results.items():
            print(key,row['starts'],row['events'],len(row['summary']))
