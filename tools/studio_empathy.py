"""Reproducible channel ablation and separate random-label control for Studio."""
import argparse
from collections import Counter
from contextlib import closing
from itertools import permutations
import json
from pathlib import Path
import random
from secrets import randbits
from statistics import mean

from psyforge.studio import actors,course,empathy,studies
from tools.studio_casino_predict import local,MODEL,sha,encode

VIEWS={'all':empathy.CHANNELS,'none':()}
for channel in empathy.CHANNELS:
    VIEWS['no_'+channel]=tuple(c for c in empathy.CHANNELS if c!=channel)
ROLES=['Мать','Отец','Ребёнок']
PROMPT=('Назови скрытую роль объекта внимания. Выбери код 0 — мать, 1 — отец, '
        '2 — ребёнок или 3 — данных недостаточно. Используй только переданные сведения.')
ROOT=Path(__file__).resolve().parents[1]
PLAN='027f8a1331880c6e3d7ac48f65cbb0ed86df6b01f7ff13d9925ffb18070c77f3'


def stamp():
    if sha((ROOT/'docs/studio/v7/empathy-protocol.md').read_bytes())!=PLAN:
        raise ValueError('Изменён протокол')
    models={m['name']:m['digest'] for m in local('tags')['models']}
    return dict(model=MODEL,digest=models[MODEL],protocol=PLAN,code=sha(Path(__file__).read_bytes()),
                engine=studies.sources(True),runtime=local('version')['version'])


def save(path,data):
    if path.exists():
        if path.read_bytes()!=encode(data):
            raise ValueError('Результат изменён')
    else:
        with path.open('xb') as f:
            f.write(encode(data))
    return sha(path.read_bytes())


def scenarios():
    n=0
    for layout in range(4):
        for i,name in enumerate('ABC'):
            scene=course.stage(list('ABC'),layout)
            target=scene[name]['look']
            if (layout+i)%2==0:
                scene[target]['look']=name
            for move in ('Подойти','Отойти'):
                yield 74100+n,scene,name,{target:move}
                n+=1


def prompt(scene,name,actions,channels):
    reading=empathy.observe(scene,empathy.aliases(scene),name,None,actions,channels)
    private=empathy.view(reading,dict(feel='пока неизвестно',memory=[]))
    return reading,private


def guess(view,seed,folder,answer=None):
    details=dict(view)
    if answer is not None:
        details['раскрытая_роль_цели']=ROLES[answer]
    body=dict(model=MODEL,stream=False,system=PROMPT,prompt=actors.canonical(details),
              options=dict(temperature=0,num_ctx=4096,num_predict=64,seed=seed),
              format=dict(type='object',properties=dict(code=dict(type='integer',enum=[0,1,2,3])),
                          required=['code'],additionalProperties=False))
    path=folder/sha(encode(body))
    if not path.exists():
        reply=local('generate',body)
        if reply.get('model')!=MODEL or reply.get('done_reason')!='stop':
            raise ValueError('Ответ не завершён')
        result=json.loads(reply['response'])['code']
        if type(result) is not int or result not in range(4):
            raise ValueError('Неверный код')
        save(path,result)
    return json.loads(path.read_bytes())


def blind(folder):
    folder.mkdir(exist_ok=True,parents=True)
    identity=stamp()
    save(folder/'config',identity)
    rows=[]
    with closing(actors.Interview(folder/'choices.sqlite',MODEL,identity['digest'])) as actor:
        for seed,scene,name,actions in scenarios():
            row=dict(seed=seed,conditions={})
            for arm,channels in VIEWS.items():
                reading,view=prompt(scene,name,actions,channels)
                reply=actor.ask(reading['alias'],empathy.TASK,view,course.MOVES,seed)
                row['conditions'][arm]=dict(tension=reading['state']['tension'],move=reply['intent'],
                                             mood=reply['feeling'],draw=reply['draw'])
                if arm=='all':
                    row['guess']=guess(view,seed,folder)
            rows.append(row)
            print(seed,flush=True)
    if stamp()!=identity:
        raise ValueError('Среда изменилась')
    print(save(folder/'sealed',dict(identity=identity,rows=rows)))


def comparisons(rows):
    n=len(rows)
    def matches(k):
        correct=sum(r[k]==r['target'] for r in rows)
        missing=sum(r[k]==3 for r in rows)
        return dict(n=n,correct=correct,wrong=n-correct-missing,abstain=missing,
                    accuracy=correct/n,precision=correct/(n-missing) if n!=missing else None)
    arms={}
    for arm in VIEWS:
        pairs=[(r['conditions']['all'],r['conditions'][arm]) for r in rows]
        arms[arm]=dict(changed=sum(a['move']!=b['move'] for a,b in pairs),
                       mood_changed=sum(a['mood']!=b['mood'] for a,b in pairs),
                       abs_tension_delta=mean(abs(a['tension']-b['tension']) for a,b in pairs),
                       moves=dict(Counter(b['move'] for _,b in pairs)))
    rng=random.Random(74124)
    hits=sorted(sum(r['guess']==rng.randrange(3) for r in rows) for _ in range(10000))
    return dict(arms=arms,blind=matches('guess'),leak=matches('leak'),
                null_hits=dict(mean=mean(hits),interval=[hits[250],hits[9749]],
                               p=(1+sum(h>=matches('guess')['correct'] for h in hits))/10001))


def reveal(folder,key):
    data=(folder/'sealed').read_bytes()
    if sha(data)!=key:
        raise ValueError('Изменён слепой прогноз')
    result=json.loads(data)
    if result['identity']!=stamp():
        raise ValueError('Среда изменилась')
    allocation=folder/'allocation'
    if not allocation.exists():
        save(allocation,dict(key=key,seed=randbits(64)))
    draw=json.loads(allocation.read_bytes())
    if draw['key']!=key:
        raise ValueError('Другая выборка')
    rng=random.Random(draw['seed'])
    for row,(seed,scene,name,actions) in zip(result['rows'],scenarios(),strict=True):
        if row['seed']!=seed:
            raise ValueError('Изменён порядок')
        assignment=rng.choice(list(permutations(range(3))))
        row['target']=assignment[list(scene).index(scene[name]['look'])]
        _,view=prompt(scene,name,actions,empathy.CHANNELS)
        row['leak']=guess(view,seed,folder,row['target'])
    if result['identity']!=stamp():
        raise ValueError('Среда изменилась')
    return dict(**result,allocation=draw,summary=comparisons(result['rows']))


def metrics(values):
    if not values:
        return dict(n=0)
    matrix=[[0,0],[0,0]]
    for p,y in values:
        matrix[int(y)][int(p>=.5)]+=1
    tn,fp=matrix[0]
    fn,tp=matrix[1]
    return dict(n=len(values),matrix=matrix,brier=mean((p-y)**2 for p,y in values),
                accuracy=(tn+tp)/len(values),false_positive=fp/(tn+fp) if tn+fp else None,
                sensitivity=tp/(tp+fn) if tp+fn else None)


def archive(files):
    table={k:[] for k in [*VIEWS,'never','uniform']}
    starts=[]
    for path in files:
        with closing(studies.open_study(path.parent,path.stem)) as db:
            report=studies.manifest(db)
            studies.integrity(db)
            new=report['version']==8
            for part,seed,_ in report['indices']:
                if part!='validation' and not (new and part=='training'):
                    continue
                events=json.loads(studies.recording(db,part,seed))['branches'][0]['episodes']
                record=dict(study=path.stem,seed=seed,part=part,placements=0,forecasts=[])
                for i,e in enumerate(events):
                    if not e['session'].get('cast'):
                        continue
                    record['placements']+=1
                    for arm,channels in VIEWS.items():
                        for j,(reading,y) in enumerate(empathy.waves(e['frames'],channels,verify=new and arm=='all')):
                            p=reading['hypothesis']['probability']
                            table[arm].append((p,y))
                            if arm=='all':
                                table['never'].append((0,y))
                                table['uniform'].append((1/6,y))
                                record['forecasts'].append(dict(episode=i+1,index=j,probability=p,outcome=y))
                starts.append(record)
    return dict(summary={k:metrics(v) for k,v in table.items()},starts=starts)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['blind','reveal','archive'])
    parser.add_argument('folder',type=Path)
    parser.add_argument('--key')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--files',type=Path,nargs='+')
    args=parser.parse_args()
    if args.stage=='blind':
        blind(args.folder)
    else:
        result=reveal(args.folder,args.key) if args.stage=='reveal' else archive(args.files)
        print(save(args.output,result))
        print(result['summary'])
