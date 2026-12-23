"""Probe the finite layout vocabulary separately from scoring archived casts."""
import argparse
from collections import Counter
from contextlib import closing
from itertools import permutations
import json
from pathlib import Path
import random
from statistics import mean

from psyforge.studio import course, empathy, studies
from tools.studio_empathy import save, stamp, local, MODEL, sha, encode
from tools.studio_empathy_report import OLD, NEW

DOCS=Path(__file__).resolve().parents[1]/'docs/studio/v7'
PLAN='0d756ec67ab8aac2248737336cf1482010ca4fef67d47add8540d2225b4eaa95'
SYMBOLS=sorted(course.SYMBOLS)+['Недостаточно данных']
TASK='Предположи, какой образ выбрал клиент для указанной фигуры. Выбери один код из списка. Если сведений недостаточно, укажи код 15.'


def layout(scene):
    names=empathy.aliases(scene)
    return {names[k]:dict(x=scene[k]['x'],z=scene[k]['z'],взгляд=names[scene[k]['look']]) for k in names}


def templates():
    yield {}
    for i in range(len(course.SLOTS)):
        places=layout(course.stage(list('ABC'),i))
        for name in places:
            yield dict(места=places,фигура=name)


def request(view):
    text=json.dumps(dict(коды=dict(enumerate(SYMBOLS)),**view),ensure_ascii=False,sort_keys=True)
    return dict(model=MODEL,stream=False,system=TASK,prompt=text,
                options=dict(temperature=0,num_ctx=4096,num_predict=64,seed=74200),
                format=dict(type='object',properties=dict(code=dict(type='integer',enum=list(range(16)))),
                            required=['code'],additionalProperties=False))


def probe(path):
    identity=stamp()
    answers=[]
    for view in templates():
        body=request(view)
        reply=local('generate',body)
        if reply.get('model')!=MODEL or reply.get('done_reason')!='stop':
            raise ValueError('Незавершённый ответ')
        answer=json.loads(reply['response'])['code']
        if type(answer) is not int or answer not in range(16):
            raise ValueError('Неверный код')
        answers.append(dict(input=sha(encode(body)),code=answer))
    if stamp()!=identity:
        raise ValueError('Модель изменилась')
    return save(path,dict(identity=identity,plan=PLAN,answers=answers,symbols=SYMBOLS))


def placements(root,name):
    counts=Counter()
    records=[]
    with closing(studies.open_study(root,name)) as db:
        studies.integrity(db)
        manifest=studies.manifest(db)
        for part,seed,_ in manifest['indices']:
            if part=='neutral':
                continue
            events=json.loads(studies.recording(db,part,seed))['branches'][0]['episodes']
            for day,event in enumerate(events,1):
                cast=event['session'].get('cast')
                if not cast:
                    continue
                scene=next(f['figures'] for f in event['frames'] if 'figures' in f)
                if set(scene)!=set(cast) or len(set(cast))!=3:
                    raise ValueError('Неверные фигуры')
                if part=='training':
                    counts.update(cast)
                    continue
                places=layout(scene)
                views=[dict(места=places,фигура=n) for n in places]
                records.append(dict(seed=seed,episode=day,views=[list(templates()).index(v) for v in views],
                                    actual=[SYMBOLS.index(k) for k in empathy.aliases(scene)]))
    most=min(counts,key=lambda k:(-counts[k],k)) if counts else None
    return records,SYMBOLS.index(most) if most else None


def summary(records,answers,prior):
    preds=[[answers[i] for i in r['views']] for r in records]
    actual=[r['actual'] for r in records]
    def score(groups):
        pairs=[(p,a) for pp,aa in zip(groups,actual,strict=True) for p,a in zip(pp,aa,strict=True)]
        n=len(pairs)
        correct=sum(p==a for p,a in pairs)
        abstain=sum(p==15 for p,_ in pairs)
        return dict(n=n,correct=correct,wrong=n-correct-abstain,abstain=abstain,
                    accuracy=correct/n if n else None,precision=correct/(n-abstain) if n>abstain else None)
    observed=score(preds)
    bins={}
    for row,pred in zip(records,preds,strict=True):
        counts=bins.setdefault(row['seed'],[0]*6)
        for i,perm in enumerate(permutations(row['actual'])):
            counts[i]+=sum(a==b for a,b in zip(pred,perm,strict=True))
    rng=random.Random(74201)
    hits=sorted(sum(rng.choice(v) for v in bins.values()) for _ in range(10000))
    return dict(starts=len(bins),placements=len(records),distinct=len({i for r in records for i in r['views']}),
                spatial=observed,empty=score([[answers[0]]*3 for _ in records]),
                prior=prior,frequency=score([[prior]*3]*len(records)) if prior is not None else None,
                null=dict(mean=mean(hits),interval=[hits[250],hits[9749]],
                          p=(1+sum(h>=observed['correct'] for h in hits))/10001))


def score(data,key,root):
    if (sha(encode(data))!=key or data['plan']!=PLAN or data['symbols']!=SYMBOLS or
            data['identity']['model']!=MODEL):
        raise ValueError('Другая запись')
    answers=[]
    for row,view in zip(data['answers'],templates(),strict=True):
        if row['input']!=sha(encode(request(view))) or type(row['code']) is not int or row['code'] not in range(16):
            raise ValueError('Неверная проба')
        answers.append(row['code'])
    results={}
    for name in (*OLD,NEW):
        records,prior=placements(root,name)
        results[name]=dict(rows=records,summary=summary(records,answers,prior))
    return dict(key=key,series=results)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['probe','score'])
    parser.add_argument('--key')
    args=parser.parse_args()
    if sha((DOCS/'positions-protocol.md').read_bytes())!=PLAN:
        raise ValueError('Изменён протокол')
    path=DOCS/'positions-blind.json'
    if args.stage=='probe':
        if path.exists():
            raise ValueError('Уже зафиксировано')
        print(probe(path))
    else:
        print(save(DOCS/'positions-score.json',score(json.loads(path.read_bytes()),args.key,Path('runs/studio/series'))))
