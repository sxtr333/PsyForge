"""Optional pre-forecast registration of simple memory baselines for sealed studies."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import random
from statistics import mean

from tools import studio_holdout as h
from tools.studio_holdout import ACTIONS, digest, read, require, sha, write

PROTOCOL=Path(__file__).resolve().parents[1]/'docs/studio/v7/memory-control-plan.md'


def distribution(counts):
    return [counts[a]/counts.total() for a in ACTIONS]


def mix(p, q):
    return [(u+v)/2 for u,v in zip(p,q,strict=True)]


def controls(data):
    last=defaultdict(Counter)
    for r in data['development']:
        last[r['history'][-1]['action']][r['action']]+=1
    base=distribution(Counter(r['action'] for r in data['development']))
    scores={'previous':{},'personal':{},'transition':{}}
    for r in data['test']:
        key=r['id']
        actions=[v['action'] for v in r['history']]
        c=last[actions[-1]]
        scores['previous'][key]=mix(distribution(Counter(actions[-1:])),base)
        scores['personal'][key]=mix(distribution(Counter(actions)),base)
        scores['transition'][key]=[(c[a]+10*p)/(c.total()+10) for a,p in zip(ACTIONS,base)]
    return scores


def lock(data,public,checksum,plan,registration):
    require(digest(plan)==registration)
    mode=public['design']['mode']
    api=h.offline_api(plan['model_plan'],mode)
    require(h.register(data,public,checksum,api)==plan)
    return dict(receipt=checksum,registration=registration,controls=digest(controls(data)),
                protocol=sha(PROTOCOL.read_bytes()),runner=sha(Path(__file__).read_bytes()))


def compare(predictions,reference,truth,spec):
    require(set(predictions)==set(reference)==set(truth))
    def error(probs,observed):
        return sum((p-int(k==observed))**2 for p,k in zip(probs,ACTIONS,strict=True))
    ids=sorted(predictions)
    observed=[error(predictions[k],truth[k]) for k in ids]
    other=[error(reference[k],truth[k]) for k in ids]
    delta=[a-b for a,b in zip(observed,other)]
    n=len(ids)
    rng=random.Random(spec['seed'])
    reps=spec['bootstrap']
    bootstrap=sorted(sum(rng.choices(delta,k=n))/n for _ in range(reps))
    return dict(n=n,primary=mean(observed),reference=mean(other),delta=mean(delta),
                interval=[bootstrap[int(.025*reps)],bootstrap[int(.975*reps)-1]],
                leave_one_out_max=(sum(delta)-min(delta))/(n-1),
                improved=sum(x<0 for x in delta),worse=sum(x>0 for x in delta),equal=delta.count(0))


def score(data,labels,docs,design,nonce,checksum,plan,registration,record,key,proof,memory_key):
    public=h.receipt(data,labels,docs,design,nonce)
    require(digest(proof)==memory_key and proof==lock(data,public,checksum,plan,registration),
            'Подмена контроля, программы или протокола')
    checked=h.score(data,labels,docs,design,nonce,checksum,plan,registration,record,key)
    spec=plan['model_plan']
    forecast=record['forecast']
    if design['mode']=='panel':
        primary=forecast['results'][spec['primary']]
        main=checked['result']['results'][spec['primary']]
    else:
        primary=forecast['predictions']
        main=checked['result']
    pred={k:mix(forecast['base'],[int(i==v) for i in range(len(ACTIONS))]) for k,v in primary.items()}
    refs=controls(data)
    truth={'resolved':h.basic.check_labels(labels,primary)[0]}
    truth.update({k:labels[k]['actions'] for k in ('first','second')})
    results={}
    for name,y in truth.items():
        stats={k:compare(pred,r,y,spec) for k,r in refs.items()}
        expected=main if name=='resolved' else checked['labels_sensitivity'][name]
        require(all(v['primary']==expected['brier'] for v in stats.values()))
        results[name]=stats
    return dict(assessment=checked['assessment'],forecast=key,memory=memory_key,
                provenance_verified=False,comparisons=results)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['lock','score'])
    parser.add_argument('folder',type=Path)
    parser.add_argument('--receipt',required=True)
    parser.add_argument('--registration',required=True)
    parser.add_argument('--key')
    parser.add_argument('--memory')
    args=parser.parse_args()
    root=args.folder
    data=read(root/'input.json')
    plan=read(root/'plan.json')
    if args.stage=='lock':
        for name in ('forecast.json','private.json','labels.json','evidence.json','source.txt',
                     'permission.txt','protocol.txt','codebook.txt','score.json'):
            require(not (root/name).exists(),'Требуется папка оператора до прогноза')
        proof=lock(data,read(root/'receipt.json'),args.receipt,plan,args.registration)
        return write(root/'memory-lock.json',proof)
    require(args.memory and args.key,'Укажите ключи прогноза и контроля')
    result=score(data,read(root/'labels.json'),h.documents(root),read(root/'design.json'),
                 read(root/'private.json')['nonce'],args.receipt,plan,args.registration,
                 read(root/'forecast.json'),args.key,read(root/'memory-lock.json'),args.memory)
    return write(root/'memory-score.json',result)


if __name__=='__main__':
    print(main())
