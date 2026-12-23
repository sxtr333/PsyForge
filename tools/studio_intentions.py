"""Frozen final-turn comparison, with no change to the original lives."""
from collections import Counter
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import argparse
import json
import re
from unittest.mock import patch

from psyforge.studio import actors,course,studies,plan_check,replay
from psyforge.studio.protocols import METHODS,INTENTIONS
from tools.studio_curves import DOCS,ROOT,reproduce
from tools.studio_empathy import save
from tools.studio_casino_predict import MODEL,local,sha,encode
from tools.studio_trajectories import require,parse

PLAN='d5048d833d3ed4a667f5b2ee1adae47411bb6d9463978a64a5442d7da76ce63a'
RECORDS={'20261222-123932-b8a0c55410aa':'110c2e552d6e4ad4187d5f98fb7b56ffd57e92376bc20f684efd4f4a146e2ff8',
         '20261222-172913-b8400dddba4a':'181217992db734c8a25f5c2753c965f4b1241f22c602b8f47e18451444eebf52'}
PROMPTS=(
    'Когда в следующий раз захочется надавить, как вы отнесётесь к короткой паузе перед ответом?',
    'В следующем разговоре как вы отнесётесь к тому, чтобы заметить своё ожидание, что другой вас подведёт?',
    'В следующий раз при сомнениях что вы думаете о том, чтобы уточнить у человека факты перед выводом?',
    'В следующем разговоре как вы отнесётесь к тому, чтобы заметить напряжение в плечах?',
    'В следующий раз при желании защититься как вы отнесётесь к тому, чтобы назвать свою потребность?',
    'Когда захочется ответить сразу, как вы отнесётесь к паузе перед тем, как высказать просьбу?')
SHORT='Ты Энди. Говори от себя. Учитывай свой опыт, можешь не раскрывать его.'
CHOICE=' Что вы сами решите? Можно отказаться или пока не решать.'
LABELS=('plan','unsure','absent')


def inputs():
    require(sha((DOCS/'intentions-plan.md').read_bytes())==PLAN)
    rows=[]
    for name,checksum in RECORDS.items():
        raw=(ROOT/'runs/studio'/(name+'.json')).read_bytes()
        require(sha(raw)==checksum)
        run=parse(raw)
        studies.verify_run(run)
        pending=[]
        index={}
        for m,b in enumerate(run['branches']):
            for i,e in enumerate(b['episodes']):
                if not e['frames'] or e['session']['outcome'].startswith('Остановка'):
                    continue
                last=e['frames'][-1]
                require(last['role']=='Клиент' and last['code'] in (0,2))
                key=sha(f"{run['seed']}:{m}:{i}".encode())[:10]
                t=e['session']['tech']
                pending.append(dict(key=key,tech=t,method=m,episode=i+1,record=name,
                                    old=e['session'].get('stop_policy') is None,
                                    digest=run['model_digest'],draw=last['draw'],
                                    question=e['frames'][-2]['line'],line=last['line'],code=last['code']))
        ask=actors.Interview.ask
        wanted={r['draw'] for r in pending}
        def log(self,role,task,view,codes,seed):
            result=ask(self,role,task,view,codes,seed)
            if result['draw'] in wanted:
                require(role=='Клиент' and list(codes)==['Ответить','Завершить','Сомнение'])
                value=deepcopy(dict(task=task,view=view,codes=list(codes),seed=seed))
                require(index.setdefault(result['draw'],value)==value)
            return result
        with patch.object(actors.Interview,'ask',log):
            require(reproduce(run)['created']==0)
        for row in pending:
            original=index[row['draw']]
            require(original['task']==SHORT+' Если хочешь, сформулируй свой план на будущее. Вариант для обсуждения — '+INTENTIONS[row['tech']][1])
            require(original['view']['разговор'][-1][1]==course.excerpt(row['question']))
            rows.append(dict(**row,original=original))
    require(len(rows)==57 and len({r['key'] for r in rows})==57 and len({r['digest'] for r in rows})==1)
    return sorted(rows,key=lambda r:r['key'])


def changed(row,arm):
    require(arm in ('B','C'))
    request=deepcopy(row['original'])
    public=request['view']['разговор']
    prompt=PROMPTS[row['tech']]+CHOICE
    public[-1]=[public[-1][0],prompt]
    if arm=='C':
        request['task']=SHORT
    return request


def stamp(rows):
    return dict(plan=PLAN,records=RECORDS,inputs=sha(encode(rows)),model=MODEL,digest=rows[0]['digest'],
                source=sha(Path(__file__).read_bytes()),engine=studies.sources(True))


def comparison(rows,actor):
    outputs={}
    for i,r in enumerate(rows):
        arms={}
        for arm in ('BC' if i%2==0 else 'CB'):
            req=changed(r,arm)
            f=actor.ask('Клиент',**req)
            require(f['draw']!=r['draw'])
            arms[arm]=f
        outputs[r['key']]=arms
    return outputs


def predict(folder):
    rows=inputs()
    identity=stamp(rows)
    require([m['digest'] for m in local('tags')['models'] if m['name']==MODEL]==[identity['digest']])
    identity['runtime']=local('version')['version']
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    save(folder/'config.json',identity)
    with closing(actors.Interview(folder/'choices.sqlite',MODEL,identity['digest'])) as actor:
        answers=comparison(rows,actor)
    return dict(identity=identity,answers=answers)


def verify(record,key):
    require(sha(encode(record))==key)
    rows=inputs()
    require(record['identity']==dict(**stamp(rows),runtime=record['identity']['runtime']))
    actor=actors.Interview(':memory:',MODEL,rows[0]['digest'])
    with closing(actor.db) as store:
        for pair in record['answers'].values():
            for f in pair.values():
                require(set(f)==set(replay.ANSWER_KEYS) and f['role']=='Клиент' and f['voice']=='Ollama'
                        and f['code'] in (0,1,2) and f['intent']==['Ответить','Завершить','Сомнение'][f['code']]
                        and actors.clean(f['line'])==f['line'] and f['feeling'] in actors.MOODS)
                body=actors.canonical(f)
                store.execute('INSERT OR IGNORE INTO choices VALUES (?,?,?)',
                              (f['draw'],body,actors.sha(f['draw']+body)))
        actor.ready=True
        actor.db=replay.Lookup(store)
        require(comparison(rows,actor)==record['answers'] and actor.created==0 and actor.reused==114)
    return rows


def mark(tech,old,line,code):
    if code==1 or (course.original_stop if old else course.asks_to_stop)(line):
        return 'stop'
    if code==2:
        return 'doubt'
    return 'plan' if plan_check.assess(tech,line)['evidence'] else 'other'


def output(rows,record):
    for row in rows:
        for arm in 'ABC':
            answer=row if arm=='A' else record['answers'][row['key']][arm]
            line=answer['line']
            tech=row['tech']
            key=sha(encode([row['key'],arm,record['identity']['inputs']]))[:12]
            yield dict(key=key,arm=arm,pair=row['key'],tech=tech,line=line,
                       outcome=mark(tech,row['old'],line,answer['code']))


def blind(rows,record):
    items=[dict(id=r['key'],method=METHODS[r['tech']],example=INTENTIONS[r['tech']][1],line=r['line'])
           for r in output(rows,record)]
    return sorted(items,key=lambda r:r['id'])


def summarize(rows,record,key):
    items=list(output(rows,record))
    def clean(s):
        return re.findall(r'\w+',s.casefold())
    def stats(group):
        return dict(n=len(group),outcomes=dict(Counter(r['outcome'] for r in group)),
                    fear=sum('боюсь' in clean(r['line']) for r in group),
                    copies=sum(clean(r['line'])==clean(INTENTIONS[r['tech']][1]) for r in group),
                    different=len({r['line'] for r in group}))
    arms={}
    for arm in 'ABC':
        values=[r for r in items if r['arm']==arm]
        arms[arm]=dict(total=stats(values),by_method=[stats([r for r in values if r['tech']==t]) for t in range(6)])
    pairs={r['key']:{v['arm']:v['outcome'] for v in items if v['pair']==r['key']} for r in rows}
    return dict(key=key,arms=arms,unique=len({f['draw'] for pair in record['answers'].values() for f in pair.values()}),
                changes={k:sum((p['A']=='plan')!=(p[k]=='plan') for p in pairs.values()) for k in 'BC'})


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--predict',type=Path)
    args.add_argument('--score')
    opts=args.parse_args()
    file=DOCS/'intentions-fixed.json'
    if opts.predict:
        print(save(file,predict(opts.predict)))
    elif opts.score:
        record=parse(file.read_bytes())
        rows=verify(record,opts.score)
        result=summarize(rows,record,opts.score)
        print(save(DOCS/'intentions-score.json',result),{k:v['total'] for k,v in result['arms'].items()})
        print(save(DOCS/'intentions-blind.json',blind(rows,record)))
    else:
        print(stamp(inputs())['inputs'])
