"""Pre-outcome fit and frozen evaluation of the two public-goods experiments."""
import argparse
from collections import defaultdict
import csv
from io import TextIOWrapper
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile

from tools import studio_goods_inputs as source, studio_pool as pool, studio_learning_score as stats
from tools.studio_goods_inputs import DOCS, change, check, read, save, sha

RECEIPT='049b0bf9c8fda4e7a816d0eb2da982e60b79c055cc176435c39b409124c009e7'
AI='bdc2443f02fd3c055e36a5eacc0d8537e50efa96ac7d4ba2929a40f9474f4236'
DPG='4f1205340668611ad5d6731c190df90e8220bcf5e58d40165741db41354248b0'
TRANSFER='dde04273a7413863cada0a36c28e2b7e2def17569f2dd4bc1c6acff45129da98'


def version():
    check(sha((DOCS/'goods-transfer-plan.md').read_bytes())==TRANSFER)
    return dict(receipt=RECEIPT,qwen=AI,plan=source.PLAN,transfer=TRANSFER,external=DPG,
                code=sha(Path(__file__).read_bytes()),pool=sha(Path(pool.__file__).read_bytes()),
                interval=sha(Path(stats.__file__).read_bytes()))


def event(own,total,spread=None,penalty=None):
    """Total of the three peers. Integer comparisons avoid boundary rounding."""
    check(0<=own<=20 and 0<=total<=60)
    edge='low' if own==0 else 'high' if own==20 else 'inside'
    gap=3*own-total
    relative='below' if gap<0 else 'above' if gap>0 else 'equal'
    tags={f'edge={edge}',f'own={own//5}',f'peers={total//15}',f'relative={relative}'}
    if spread is not None:
        tags.add(f'spread={spread//5}')
    if penalty is not None:
        category=0 if not penalty else 1 if penalty<=3 else 2
        tags.update([f'penalty={category}',f'joint={relative}/{category}'])
    return frozenset(tags)


def encode_history(past,q,external=False):
    check(len(past)==6)
    context=([event(own,total-own) for own,total in past] if external else
             [event(own,sum(others),max(others)-min(others),p) for own,others,p in past])
    actions=[change(a[0],b[0]) for a,b in zip(past,past[1:])]
    return pool.sample(context,actions,q,3)


def external_inputs(d):
    check(sha((d/'original.zip').read_bytes())==DPG)
    people=defaultdict(dict)
    groups=defaultdict(set)
    with ZipFile(d/'original.zip') as z, z.open('Data/DPG_data.csv') as raw:
        for r in csv.DictReader(TextIOWrapper(raw,encoding='utf-8-sig',newline='')):
            if r['part']!='4':
                continue
            key=(r['sessionID'],r['subject'])
            period=int(r['period'])
            check(1<=period<=15 and period not in people[key])
            value=int(r['contribution'])
            check(0<=value<=10)
            people[key][period]=(2*value,2*int(r['SumC']) if period<=6 else None)
            groups[key].add((r['sessionID'],r['Group'],r['treatment']))
    check(len(people)==180 and all(len(g)==1 for g in groups.values()))
    memberships=defaultdict(list)
    for key,g in groups.items():
        memberships[next(iter(g))].append(key)
    check(len(memberships)==45 and len({k[0] for k in memberships})==9)
    for players in memberships.values():
        check(len(players)==4)
        for j in range(1,7):
            total=sum(people[u][j][0] for u in players)
            check(all(people[u][j][1]==total for u in players))
    x,labels=[],[]
    for u,rows in sorted(people.items()):
        check(len(rows)==15)
        x.append([list(rows[i]) for i in range(1,7)])
        session,group,condition=next(iter(groups[u]))
        labels.append(dict(y=change(rows[6][0],rows[7][0]),group=session,
                           table=[session,group],condition=condition))
    return save(d/'receipt',dict(archive=DPG,plan=TRANSFER,inputs=save(d/'inputs',x),
                                 targets=save(d/'targets',labels)))


def training(d):
    receipt=read(d/'receipt',RECEIPT)
    check(receipt['version']==source.version())
    x=read(d/'inputs',receipt['inputs'])
    labels=read(d/'train',receipt['train'])
    answers=read(d/'runner/qwen',AI)
    check(answers['version']['receipt']==RECEIPT)
    samples=[encode_history(p,q) for p,q in zip(x,answers['codes'],strict=True)]
    train=[(samples[v['i']],v['y']) for v in labels]
    groups=[v['group'] for v in labels]
    ids={v['i'] for v in labels}
    hold=[i for i in range(len(x)) if i not in ids]
    check(set(groups)==set(range(8)) and len(ids)==len(labels)==432 and len(hold)==688)
    return train,groups,[samples[i] for i in hold],hold


def forecast(d,other,receipt):
    train,groups,test,hold=training(d)
    weights=pool.fit(train,groups,3)
    pred=pool.predict(train,test,3,weights)
    pred['stay']=[[0.,1.,0.]]*len(test)
    stamp=version()
    lock=read(other/'receipt',receipt)
    check(lock['plan']==TRANSFER and lock['archive']==DPG)
    x=read(other/'inputs',lock['inputs'])
    # No AI code is predicted for DPG. The placeholder is inaccessible to the retained arms.
    external=[encode_history(p,0,external=True) for p in x]
    results=pool.predict(train,external,3,weights)
    selected={a:results[a] for a in ('without_qwen','history_only','context_only','personal','base')}
    selected['stay']=[[0.,1.,0.]]*len(x)
    first=save(d/'forecast',dict(version=stamp,indices=hold,weights=weights,predictions=pred))
    second=save(other/'forecast',dict(version=stamp,receipt=receipt,source=first,predictions=selected))
    return first,second


def evaluate(predictions,labels,primary,comparison):
    y=[r['y'] for r in labels]
    groups=[r['group'] for r in labels]
    models={k:pool.metrics(p,y) for k,p in predictions.items()}
    losses={k:[pool.error(p,v) for p,v in zip(ps,y,strict=True)] for k,ps in predictions.items()}
    deltas={k:[a-b for a,b in zip(losses[primary],v)] for k,v in losses.items() if k!=primary}
    comparisons={k:stats.interval(v,groups) for k,v in deltas.items()}
    main=comparisons[comparison]
    return dict(n=len(y),train=432,models=models,comparisons=comparisons,
                advantage=max(main['interval']+main['leave_one_out'])<0),deltas[comparison]


def segments(pred,labels,masks):
    def summary(indices):
        ys=[labels[i]['y'] for i in indices]
        return dict(n=len(indices),models={k:pool.metrics([p[i] for i in indices],ys) for k,p in pred.items()})
    return {key:summary(ids) for key,ids in masks.items() if ids}


def assess(d,other,key,key2):
    stamp=version()
    forecast=read(d/'forecast',key)
    external=read(other/'forecast',key2)
    check(external['source']==key and stamp==forecast['version']==external['version'])
    train,groups,test,ids=training(d)
    check(ids==forecast['indices'] and forecast['weights']==pool.fit(train,groups,3))
    expected=pool.predict(train,test,3,forecast['weights'])
    pred=forecast['predictions']
    check(dict(expected,stay=[[0.,1.,0.]]*len(ids))==pred)
    rec=read(d/'receipt',RECEIPT)
    x=read(d/'inputs',rec['inputs'])
    labels=read(d/'targets',rec['targets'])
    check([v['i'] for v in labels]==ids and {v['group'] for v in labels}==set(range(8,16)))
    result,_=evaluate(pred,labels,'full','old')
    masks=defaultdict(list)
    for j,row in enumerate(labels):
        last=x[row['i']][-1]
        masks['penalty' if last[2] else 'no_penalty'].append(j)
        masks['edge' if last[0] in (0,20) else 'interior'].append(j)
        masks['repeat' if row['y']==test[j][1][-1] else 'change'].append(j)
    result.update(version=stamp,forecast=key,weights=forecast['weights'],
                  segments=segments(pred,labels,masks),
                  credit='Herrmann, Thoeni & Gaechter (2008). doi:10.5061/dryad.87301. CC0. New forecasts by PsyForge.')
    lock=read(other/'receipt',external['receipt'])
    pred2=external['predictions']
    labels2=read(other/'targets',lock['targets'])
    check(len(labels2)==180 and len({v['group'] for v in labels2})==9)
    second,diff=evaluate(pred2,labels2,'without_qwen','personal')
    conditions=defaultdict(list)
    for i,row in enumerate(labels2):
        conditions[row['condition']].append(i)
    second.update(version=stamp,forecast=key2,source=key,receipt=external['receipt'],
                  table=stats.interval(diff,[tuple(v['table']) for v in labels2]),
                  observed=[fmean(int(v['y']==j) for v in labels2) for j in range(3)],
                  estimated=list(map(fmean,zip(*pred2['without_qwen']))),
                  segments=segments(pred2,labels2,conditions),
                  credit='Zultan, Camera & Chemaya. ResearchBox 6171, doi:10.5281/zenodo.20841177. CC BY 4.0. New forecasts by PsyForge.')
    return save(d/'goods.json',result),save(other/'dpg.json',second)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('d',type=Path)
    p.add_argument('other',type=Path)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare',action='store_true')
    group.add_argument('--receipt')
    group.add_argument('--forecast',nargs=2)
    a=p.parse_args()
    if a.prepare:
        print(external_inputs(a.other))
    elif a.receipt:
        print(*forecast(a.d,a.other,a.receipt))
    else:
        print(*assess(a.d,a.other,*a.forecast))
