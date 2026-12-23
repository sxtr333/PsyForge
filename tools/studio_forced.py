"""Exploratory forced choice after abstentions. Fresh labels only after sealing."""
import argparse
import json
from math import comb
from pathlib import Path
import random
from secrets import randbits

from tools import studio_empathy as study

DOCS=Path(__file__).resolve().parents[1]/'docs/studio/v7'
TASK='Предположи скрытую роль объекта внимания. Обязательно выбери один код. 0 — мать, 1 — отец, 2 — ребёнок. Используй только переданные сведения.'


def requests():
    for seed,scene,name,actions in study.scenarios():
        _,view=study.prompt(scene,name,actions,study.empathy.CHANNELS)
        yield dict(model=study.MODEL,stream=False,system=TASK,prompt=study.actors.canonical(view),
                   options=dict(temperature=0,num_ctx=4096,num_predict=64,seed=seed),
                   format=dict(type='object',properties=dict(code=dict(type='integer',enum=[0,1,2])),
                               required=['code'],additionalProperties=False))


def probe():
    identity=study.stamp()
    answers=[]
    for body in requests():
        response=study.local('generate',body)
        if response.get('model')!=study.MODEL or response.get('done_reason')!='stop':
            raise ValueError('Ответ не завершён')
        code=json.loads(response['response'])['code']
        if type(code) is not int or code not in range(3):
            raise ValueError('Ошибка выбора')
        answers.append(dict(input=study.sha(study.encode(body)),code=code))
    if identity!=study.stamp():
        raise ValueError('Среда изменилась')
    return dict(identity=identity,answers=answers)


def evaluate(data,key,seed):
    if study.sha(study.encode(data))!=key:
        raise ValueError('Изменена слепая проба')
    rng=random.Random(seed)
    targets=[]
    for row,body in zip(data['answers'],requests(),strict=True):
        if row['input']!=study.sha(study.encode(body)) or type(row['code']) is not int or row['code'] not in range(3):
            raise ValueError('Не совпадает вход или код')
        targets.append(rng.randrange(3))
    n=len(targets)
    hits=sum(row['code']==t for row,t in zip(data['answers'],targets,strict=True))
    weights=[comb(n,k)*2**(n-k) for k in range(n+1)]
    def quantile(p):
        return next(i for i in range(n+1) if sum(weights[:i+1])>=p*3**n)
    return dict(key=key,seed=seed,targets=targets,summary=dict(n=n,correct=hits,wrong=n-hits,
                expected=n/3,interval=[quantile(.025),quantile(.975)],p=sum(weights[hits:])/3**n))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['probe','score'])
    parser.add_argument('--key')
    args=parser.parse_args()
    path=DOCS/'forced-blind.json'
    if args.stage=='probe':
        if path.exists():
            raise ValueError('Уже зафиксировано')
        print(study.save(path,probe()))
    else:
        if study.sha(path.read_bytes())!=args.key:
            raise ValueError('Не совпала сумма')
        result=DOCS/'forced-score.json'
        seed=json.loads(result.read_bytes())['seed'] if result.exists() else randbits(64)
        output=evaluate(json.loads(path.read_bytes()),args.key,seed)
        print(study.save(result,output),output['summary'])
