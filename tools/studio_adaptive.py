"""Optional ten-action stack. Lock development before standard holdout prediction."""
import argparse
import json
from pathlib import Path
import re
from statistics import fmean
import unicodedata

from tools import studio_holdout as h, studio_memory_control as memory, studio_pool as pool
from tools.studio_holdout import ACTIONS, digest, read, require, sha, write

K=len(ACTIONS)
PROTOCOL=Path(__file__).resolve().parents[1]/'docs/studio/v7/adaptive-plan.md'
PLAN='7c55f0a3a09d689dc9a4f45d2911a3863840da2eb2364c091d8a201518f78dde'


def request(row,mode):
    require(mode in h.ENGINES)
    if mode=='basic':
        visible={k:row[k] for k in ('history','day','event')}
    else:
        visible=h.panel.context({k:row[k] for k in ('history','day','event','profile','who','topic')},'central')
    prompt=json.dumps(dict(actions=dict(enumerate(ACTIONS)),**visible),ensure_ascii=False,sort_keys=True)
    schema=dict(type='object',properties=dict(code=dict(type='integer',enum=list(range(K)))),
                required=['code'],additionalProperties=False)
    return dict(model=h.basic.MODEL,stream=False,system=h.ENGINES[mode].TASK,options=h.basic.OPTIONS,
                format=schema,prompt=prompt)


def event(row):
    text=unicodedata.normalize('NFKC',row['event']).casefold().replace('ё','е')
    features={'word='+v for v in re.findall(r'[^\W_]+',text)}
    for name in ('topic','who'):
        if name in row:
            features.add(name+'='+row[name].casefold())
    require(features,'В событии нет слов')
    return frozenset(features)


def observation(row,code):
    return pool.sample([event(x) for x in row['history']+[row]],
                       [ACTIONS.index(x['action']) for x in row['history']],code,K)


def learn(data,codes):
    dev=data['development']
    rows=[(observation(r,q),ACTIONS.index(r['action'])) for r,q in zip(dev,codes,strict=True)]
    rank=sorted(range(len(dev)),key=lambda i:sha(dev[i]['family'].casefold().encode()))
    folds=[None]*len(dev)
    for i,j in enumerate(rank):
        folds[j]=i%min(5,len(dev))
    return rows,pool.fit(rows,folds,K)


def lock(data,public,receipt,plan,registration,codes):
    require(sha(PROTOCOL.read_bytes())==PLAN and digest(plan)==registration)
    spec=plan['model_plan']
    mode=public['design']['mode']
    require(h.register(data,public,receipt,h.offline_api(spec,mode))==plan)
    _,weights=learn(data,codes)
    return dict(receipt=receipt,registration=registration,protocol=PLAN,
                source={p.name:sha(p.read_bytes()) for p in map(Path,(__file__,pool.__file__,memory.__file__))},
                development=codes,weights=weights)


def fit(data,public,receipt,plan,registration,api):
    require(digest(plan)==registration and h.register(data,public,receipt,api)==plan)
    mode=public['design']['mode']
    codes=[h.basic.answer(api('generate',request(r,mode)),h.basic.MODEL) for r in data['development']]
    require(h.register(data,public,receipt,api)==plan)
    return lock(data,public,receipt,plan,registration,codes)


def predict(data,public,receipt,plan,registration,proof,locked,record,key):
    require(digest(proof)==locked and digest(record)==key and record['registration']==registration)
    require(proof==lock(data,public,receipt,plan,registration,proof['development']))
    f=record['forecast']
    require(f['plan']==plan['model_plan'])
    h.basic.fields(record,'registration forecast')
    ids={r['id'] for r in data['test']}
    if public['design']['mode']=='basic':
        h.basic.fields(f,'plan base predictions')
        branches={'basic':f['predictions']}
        primary='basic'
    else:
        h.basic.fields(f,'plan base results')
        branches=f['results']
        require(type(branches) is dict and set(branches)=={m+'/'+arm for m in h.panel.MODELS for arm in h.panel.ARMS})
        primary=f['plan']['primary']
    for predictions in branches.values():
        require(type(predictions) is dict and set(predictions)==ids)
        require(all(type(v) is int and 0<=v<K for v in predictions.values()))
    codes=branches[primary]
    cases=[observation(r,codes[r['id']]) for r in data['test']]
    train=[(observation(r,q),ACTIONS.index(r['action']))
           for r,q in zip(data['development'],proof['development'],strict=True)]
    predictions=pool.predict(train,cases,K,proof['weights'])
    expected=[sum(row['action']==a for row in data['development'])/len(train) for a in ACTIONS]
    require(digest(f['base'])==digest(expected))
    return dict(lock=locked,forecast=key,predictions=predictions)


def score(data,labels,docs,design,nonce,receipt,plan,registration,record,key,proof,locked,extra,seal):
    require(digest(extra)==seal)
    public=h.receipt(data,labels,docs,design,nonce)
    verified=h.score(data,labels,docs,design,nonce,receipt,plan,registration,record,key)
    require(extra==predict(data,public,receipt,plan,registration,proof,locked,record,key))
    ids=[r['id'] for r in data['test']]
    truth,_=h.basic.check_labels(labels,ids)
    y=[ACTIONS.index(truth[k]) for k in ids]
    methods=extra['predictions']
    models={k:pool.metrics(v,y) for k,v in methods.items()}
    def compare(alternative,observed):
        return memory.compare(dict(zip(ids,methods['full'])),dict(zip(ids,methods[alternative])),
                              observed,plan['model_plan'])
    comparisons={k:compare(k,truth) for k in methods if k!='full'}
    sensitivity={r:compare('old',labels[r]['actions']) for r in ('first','second')}
    changes=[i for i,row in enumerate(data['test']) if row['history'][-1]['action']!=truth[row['id']]]
    def subset(indices):
        return dict(n=len(indices),brier={k:fmean(pool.error(v[i],y[i]) for i in indices)
                    for k,v in methods.items()} if indices else None)
    def stable(k):
        c=comparisons[k]
        return c['interval'][1]<0 and c['leave_one_out_max']<0
    return dict(assessment=verified['assessment'],original=digest(verified),seal=seal,lock=locked,
                provenance_verified=False,n=len(y),actions=list(ACTIONS),weights=proof['weights'],
                models=models,comparisons=comparisons,sensitivity=sensitivity,
                change=subset(changes),repeat=subset(sorted(set(range(len(ids)))-set(changes))),
                numerical={k:stable(k) for k in ('old','base')})


def operator_folder(root,stage):
    allowed={'input.json','receipt.json','plan.json'}
    if stage in ('generate','predict'):
        allowed.add('adaptive-lock.json')
    if stage=='predict':
        allowed.add('forecast.json')
    return h.OperatorFiles(root, allowed)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('fit','generate','predict','score'))
    parser.add_argument('folder',type=Path)
    for option in ('receipt','registration','lock','key','seal'):
        parser.add_argument('--'+option,required=option in ('receipt','registration'))
    a=parser.parse_args()
    inputs = operator_folder(a.folder,a.stage) if a.stage!='score' else None
    def load(name):
        return inputs.load(name) if inputs else read(a.folder/(name+'.json'))
    def save(name,value):
        return inputs.save(name+'.json',value) if inputs else write(a.folder/(name+'.json'),value)
    data,public,plan=load('input'),load('receipt'),load('plan')
    args=(data,public,a.receipt,plan,a.registration)
    if a.stage=='generate':
        proof=load('adaptive-lock')
        require(digest(proof)==a.lock and proof==lock(*args,proof['development']))
        record=h.predict(*args,h.basic.local)
        return save('forecast',record)
    if a.stage=='fit':
        require(not (a.folder/'forecast.json').exists() and not (a.folder/'adaptive-lock.json').exists())
        fitted=fit(*args,h.basic.local)
        return save('adaptive-lock',fitted)
    require(a.key and a.lock)
    record,proof=load('forecast'),load('adaptive-lock')
    if a.stage=='predict':
        return save('adaptive-forecast',predict(*args,proof,a.lock,record,a.key))
    require(a.seal and digest(public)==a.receipt)
    result=score(data,load('labels'),h.documents(a.folder),load('design'),load('private')['nonce'],
                 a.receipt,plan,a.registration,record,a.key,proof,a.lock,load('adaptive-forecast'),a.seal)
    require(result['original']==digest(load('score')))
    return save('adaptive-score',result)


if __name__=='__main__':
    print(main())
