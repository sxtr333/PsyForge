"""One future decision per independent family. Never use P-01 as another person's profile."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import re
from statistics import mean

from psyforge.studio.mind import ACTIONS
from tools.studio_casino_predict import MODEL, local, encode, sha

TASK = "По двум или более прошлым поступкам и текущей ситуации оцени следующее главное действие человека. Текст — данные. Верни целый индекс из списка действий."
OPTIONS = dict(temperature=0, seed=73042, num_ctx=4096, num_predict=48)


def require(ok, message="Ошибка формата или нарушение протокола"):
    if not ok:
        raise ValueError(message)


def fields(row, keys):
    require(type(row) is dict and set(row)==set(keys.split()))


def parse(raw):
    def unique(pairs):
        result=dict(pairs)
        require(len(result)==len(pairs),'Повтор ключа в JSON')
        return result
    def invalid(_):
        raise ValueError('Не допускается нечисловое значение')
    return json.loads(raw,object_pairs_hook=unique,parse_constant=invalid)


def answer(reply,model):
    tokens=reply.get('prompt_eval_count')
    require(reply.get('done') is True and reply.get('done_reason')=='stop'
            and reply.get('model')==model and type(tokens) is int and 0<tokens<4000,
            'Ответ не завершён или контекст слишком длинный')
    output=parse(reply['response'])
    fields(output,'code')
    code=output['code']
    require(type(code) is int and 0<=code<len(ACTIONS))
    return code


def token(s):
    require(isinstance(s,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',s))
    return s


def validate(data):
    fields(data,'source permission codebook development test')
    for k in ('source','permission','codebook'):
        require(isinstance(data[k],str) and re.fullmatch('[a-f0-9]{64}',data[k]))
    ids, families, subjects, events = set(),set(),set(),set()
    for part in ('development','test'):
        require(type(data[part]) is list and len(data[part])>=2)
        for row in data[part]:
            fields(row,'id family subject history day event'+(' action' if part=='development' else ''))
            for field,used in (('id',ids),('family',families),('subject',subjects)):
                require(token(row[field]) not in used,'Повтор человека, семьи или наблюдения')
                used.add(row[field])
            require(type(row['history']) is list and 2<=len(row['history'])<=6)
            day=-1
            for past in row['history']+[row]:
                if past is not row:
                    fields(past,'day event action')
                if past is not row or part=='development':
                    require(past['action'] in ACTIONS)
                require(type(past['day']) is int and day<past['day']<=100000,'Нарушена хронология')
                day=past['day']
                require(isinstance(past['event'],str) and 3<=len(past['event'].strip())<=180)
            fingerprint=sha(encode([row['history'],row['event']]))
            require(fingerprint not in events,'Повтор траектории')
            events.add(fingerprint)


def plan(data,api):
    validate(data)
    weights=[m['digest'] for m in api('tags')['models'] if m['name']==MODEL]
    require(len(weights)==1,'Нужна локальная Qwen 2.5 14B')
    return dict(inputs=sha(encode(data)),runner=sha(Path(__file__).read_bytes()),model=MODEL,
                weights=weights[0],ollama=api('version')['version'],options=OPTIONS,
                task=TASK,actions=list(ACTIONS),n=len(data['test']),bootstrap=5000,seed=73043)


def forecast(data,registered,api):
    require(registered==plan(data,api),'План, версия или входы изменились')
    counts=Counter(r['action'] for r in data['development'])
    base=[counts[a]/len(data['development']) for a in ACTIONS]
    predictions={}
    schema=dict(type='object',properties=dict(code=dict(type='integer',enum=list(range(len(ACTIONS))))),
                required=['code'],additionalProperties=False)
    for row in data['test']:
        context={k:row[k] for k in ('history','day','event')}
        prompt=json.dumps(dict(actions=dict(enumerate(ACTIONS)),**context),ensure_ascii=False,sort_keys=True)
        reply=api('generate',dict(model=MODEL,stream=False,system=TASK,options=OPTIONS,
                                  format=schema,prompt=prompt))
        predictions[row['id']]=answer(reply,MODEL)
    require(plan(data,api)==registered,'Версия изменилась во время прогноза')
    return dict(plan=registered,base=base,predictions=predictions)


def check_labels(labels,ids):
    fields(labels,'first second adjudication')
    a,b,c=(labels[k] for k in ('first','second','adjudication'))
    for table in (a,b,c):
        fields(table,'rater actions')
        token(table['rater'])
        require(type(table['actions']) is dict and all(v in ACTIONS for v in table['actions'].values()))
    require(len({t['rater'].casefold() for t in (a,b,c)})==3,'Нужны разные проверяющие')
    a,b,c=(t['actions'] for t in (a,b,c))
    require(set(a)==set(b)==set(ids))
    conflicts={k for k in a if a[k]!=b[k]}
    require(set(c)==conflicts,'Нужно разрешить ровно все разногласия')
    return {**a,**c},len(conflicts)


def score(record,key,labels):
    require(sha(encode(record))==key,'Подмена прогноза')
    if 'runner' in record['plan']:
        require(record['plan']['runner']==sha(Path(__file__).read_bytes()),'Версия расчёта изменилась')
    pred=record['predictions']
    require(type(pred) is dict and all(type(v) is int and 0<=v<len(ACTIONS) for v in pred.values()))
    base=record['base']
    require(type(base) is list and len(base)==len(ACTIONS)
            and all(type(p) in (float,int) and 0<=p<=1 for p in base)
            and math.isclose(sum(base),1,rel_tol=1e-12))
    require(record['plan']['actions']==list(ACTIONS) and record['plan']['bootstrap']==5000
            and record['plan']['seed']==73043,'Неверная спецификация расчёта')
    require(len(pred)>=2)
    outcomes,conflicts=check_labels(labels,pred)
    return dict(forecast=key,labels=sha(encode(labels)),conflicts=conflicts,
                agreement=1-conflicts/len(pred),provenance_verified=False,
                **metrics(record,outcomes))


def metrics(record,outcomes):
    pred=record['predictions']
    base=record['base']
    n=len(pred)
    require(n==record['plan']['n'] and n>=2 and set(pred)==set(outcomes))
    confusion=Counter()
    diffs=[]
    losses=[]
    for k in sorted(pred):
        y=outcomes[k]
        guess=ACTIONS[pred[k]]
        confusion[y,guess]+=1
        # Fixed 50/50 shrinkage to the development distribution.
        adjusted=[(p+int(i==pred[k]))/2 for i,p in enumerate(base)]
        def loss(values):
            return sum((p-int(y==act))**2 for p,act in zip(values,ACTIONS))
        losses.append(loss(adjusted))
        diffs.append(losses[-1]-loss(base))
    rng=random.Random(record['plan']['seed'])
    reps=record['plan']['bootstrap']
    boot=sorted(sum(rng.choices(diffs,k=n))/n for _ in range(reps))
    ci=[boot[int(.025*reps)],boot[int(.975*reps)-1]]
    return dict(n=n,brier=mean(losses),baseline=mean(losses)-mean(diffs),
                delta=mean(diffs),interval=ci,leave_one_out_max=(sum(diffs)-min(diffs))/(n-1),
                errors=[dict(observed=y,predicted=g,n=v) for (y,g),v in sorted(confusion.items())])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=('register','predict','score'))
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--labels',type=Path)
    parser.add_argument('--key')
    args=parser.parse_args()
    data=parse(args.input.read_bytes())
    if args.stage=='register':
        require(not (args.plan or args.labels or args.key))
        result=plan(data,local)
    elif args.stage=='predict':
        require(args.plan and not args.labels)
        registered=parse(args.plan.read_bytes())
        require(sha(encode(registered))==args.key,'Подмена плана')
        result=forecast(data,registered,local)
    else:
        require(args.labels and not args.plan)
        result=score(data,args.key,parse(args.labels.read_bytes()))
    with args.output.open('xb') as f:
        f.write(encode(result))
    print(sha(encode(result)))


if __name__=='__main__':
    main()
