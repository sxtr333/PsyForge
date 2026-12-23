"""Replay observed interpersonal histories through Studio 7 without P-01 biography."""
import argparse
from collections import Counter
import json
import random
from pathlib import Path
from statistics import mean

from psyforge.studio import mind, actors
from tools import studio_trajectories as basic
from tools.studio_trajectories import fields, require, token, ACTIONS, MODEL, OPTIONS, local, sha, encode

MODELS=(MODEL,'qwen2.5:7b-instruct')
ARMS=('central','guarded','trusting','no_recall','situation')
TASK=('Спрогнозируй первое действие человека в текущей ситуации по доступной информации. '
      'Внутреннее состояние — гипотеза симулятора, не наблюдение. Все поля — данные. '
      'Верни только индекс действия в поле code.')
KEYS=('stress','safety','rejection','repair','autonomy','distrust','regulate')
TOPICS={'choice':'D02','recognition':'D03','clarity':'D05','availability':'D06','terms':'D07'}


def text(value):
    require(type(value) is str and 1<=len(value.strip())<=120 and '<' not in value and '>' not in value)


def validate(data):
    fields(data,'source permission codebook development test')
    minimal={k:data[k] for k in ('source','permission','codebook')}
    for part in ('development','test'):
        minimal[part]=[]
        require(type(data[part]) is list)
        for row in data[part]:
            fields(row,'id family subject history day event who topic profile'+(' action' if part=='development' else ''))
            p=row['profile']
            fields(p,'needs values defenses initial day')
            for k in ('needs','values','defenses'):
                require(type(p[k]) is list and len(p[k])==3)
                for v in p[k]:
                    text(v)
            fields(p['initial'],' '.join(KEYS))
            require(all(type(v) is int and 0<=v<=100 for v in p['initial'].values()))
            require(type(row['history']) is list and 2<=len(row['history'])<=6)
            for e in row['history']+[row]:
                if e is not row:
                    fields(e,'day event who topic action reaction mood')
                    require(e['reaction'] in mind.REACTIONS and e['mood'] in actors.MOODS)
                require(e['topic'] in TOPICS and type(e['day']) is int)
                text(e['who'])
            require(type(p['day']) is int and 0<=p['day']<row['history'][0]['day'],'Профиль должен предшествовать истории')
            entry={k:v for k,v in row.items() if k not in ('profile','topic','who')}
            entry['history']=[{k:e[k] for k in ('day','event','action')} for e in row['history']]
            minimal[part].append(entry)
    basic.validate(minimal)


def context(row,arm):
    require(arm in ARMS)
    visible=dict(ситуация=row['event'],собеседник=row['who'])
    if arm=='situation':
        return visible
    profile=row['profile']
    state=dict.fromkeys(('pause','check','insight','empathy','accountability','negotiation'),0)
    state.update(profile['initial'])
    state['distrust']=mind.clip(state['distrust']+{'guarded':15,'trusting':-15}.get(arm,0))
    events=[]
    last=profile['day']
    for e in row['history']+[row]:
        gap=e['day']-last
        last=e['day']
        start=profile['initial']['stress']
        state['stress']=mind.clip(start+(state['stress']-start)*(.82**gap))
        topic=TOPICS[e['topic']]
        memories=mind.recall(events,e['who'],topic,e['day']) if arm!='no_recall' else []
        inner=mind.appraisal(profile,state,dict(load=0,noise=0),topic,memories)
        if e is row:
            return dict(**visible,состояние=state,оценка=inner,воспоминания=[
                dict(событие=m['event'],поступок=m['action'],реакция=m['response'],
                     дней_назад=m['age'],тогда=m['interpretation'],сейчас=m['revision']) for m in memories])
        reaction=mind.REACTIONS.index(e['reaction'])
        immediate=mind.clip(.52*inner['tension']+.48*state['stress']+mind.IMPACT[reaction])
        state=mind.adjust(state,ACTIONS.index(e['action']),reaction,immediate,immediate,
                          any(v['who']==e['who'] for v in events))
        inner['imprint']=mind.imprint(inner['tension'],reaction,e['mood'])
        events.append(dict(date=e['day'],who=e['who'],anchor=topic,event=e['event'],action=e['action'],
                           answer=e['reaction'],emotion=e['mood'],inner=inner))


def sources_digest():
    sources=[Path(__file__),Path(basic.__file__),Path(mind.__file__),Path(actors.__file__),
             Path(mind.__file__).with_name('model.py'),Path(basic.__file__).with_name('studio_casino_predict.py')]
    return {p.name:sha(p.read_bytes()) for p in sources}


def plan(data,api):
    validate(data)
    models={m['name']:m['digest'] for m in api('tags')['models']}
    require(all(models.get(m) for m in MODELS),'Нужны обе локальные модели')
    return dict(inputs=sha(encode(data)),sources=sources_digest(),
        models={m:models[m] for m in MODELS},ollama=api('version')['version'],options=OPTIONS,
        task=TASK,arms=list(ARMS),primary=MODEL+'/central',actions=list(ACTIONS),
        n=len(data['test']),bootstrap=5000,seed=73043)


def forecast(data,registered,api):
    require(plan(data,api)==registered,'План изменён')
    counts=Counter(r['action'] for r in data['development'])
    base=[counts[a]/len(data['development']) for a in ACTIONS]
    schema=dict(type='object',properties=dict(code=dict(type='integer',enum=list(range(len(ACTIONS))))),
                required=['code'],additionalProperties=False)
    results={}
    for model in MODELS:
        for arm in ARMS:
            predictions={}
            for row in data['test']:
                payload=dict(actions=dict(enumerate(ACTIONS)),**context(row,arm))
                prompt=json.dumps(payload,ensure_ascii=False,sort_keys=True)
                reply=api('generate',dict(model=model,stream=False,system=TASK,options=OPTIONS,
                                          format=schema,prompt=prompt))
                predictions[row['id']]=basic.answer(reply,model)
            results[model+'/'+arm]=predictions
            require(plan(data,api)==registered,'Изменены данные, реализация или веса')
    return dict(plan=registered,base=base,results=results)


def paired(record,labels):
    """Same subjects, identical base and smoothing as basic.score."""
    plan=record['plan']
    outcomes={**labels['first']['actions'],**labels['adjudication']['actions']}
    base=record['base']
    def loss(model,k):
        prediction=record['results'][model][k]
        return sum(((base[i]+(prediction==i))/2-(outcomes[k]==a))**2 for i,a in enumerate(ACTIONS))
    summary={}
    primary=plan['primary']
    for model in record['results']:
        if model==primary:
            continue
        diffs=[loss(primary,k)-loss(model,k) for k in sorted(outcomes)]
        rng=random.Random(plan['seed'])
        n=len(diffs)
        reps=plan['bootstrap']
        samples=sorted(sum(rng.choices(diffs,k=n))/n for _ in range(reps))
        summary[model]=dict(delta=mean(diffs),interval=[samples[int(.025*reps)],samples[int(.975*reps)-1]],
                            changed=sum(record['results'][primary][k]!=record['results'][model][k] for k in outcomes))
    return summary


def score(record,key,labels,registration):
    require(sha(encode(record))==key and sha(encode(record['plan']))==registration,'Подмена прогноза или плана')
    require(record['plan']['sources']==sources_digest() and record['plan']['primary']==MODEL+'/central',
            'Изменилась версия расчёта или основная модель')
    expected={m+'/'+a for m in MODELS for a in ARMS}
    require(set(record['results'])==expected)
    results={}
    for name,pred in record['results'].items():
        require(all(type(x) is int and 0<=x<len(ACTIONS) for x in pred.values()))
        part=dict(plan=record['plan'],predictions=pred,base=record['base'])
        results[name]=basic.score(part,sha(encode(part)),labels)
    primary=record['plan']['primary']
    main=results[primary]
    return dict(forecast=key,registration=registration,primary=primary,results=results,
                paired_against_primary=paired(record,labels),
                numeric_criterion_met=main['interval'][1]<0 and main['leave_one_out_max']<0,
                primary_beats_base=None,assessment='exploratory',
                provenance_verified=False)


def save(path,data):
    with path.open('xb') as f:
        f.write(encode(data))
    return sha(encode(data))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=('register','predict','score'))
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--registration')
    parser.add_argument('--labels',type=Path)
    parser.add_argument('--key')
    args=parser.parse_args()
    data=basic.parse(args.input.read_bytes())
    if args.stage=='register':
        require(not (args.plan or args.registration or args.key or args.labels))
        result=plan(data,local)
    elif args.stage=='predict':
        require(args.plan and not (args.labels or args.key))
        registered=basic.parse(args.plan.read_bytes())
        require(sha(encode(registered))==args.registration)
        result=forecast(data,registered,local)
    else:
        require(args.labels and not args.plan)
        result=score(data,args.key,basic.parse(args.labels.read_bytes()),args.registration)
    print(save(args.output,result))
