"""Predict late confidence in Bang et al. experiment 4. One split per participant."""
import argparse
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile
from tools.studio_cooperation import save, sha, check, encode
from tools.studio_learning_inputs import read, DOCS
from tools import studio_learning_score as stats

ARCHIVE='299f50fa4eb470c971c33abb61a1cd053133bdff238d2318019d86f95be162ba'
PLAN='388c59a06d927342a826115d46fda6ea87790c8e28a59d9406a6dc4b1ee8fc31'
PAST=('own','accuracy','order')
PARTNER=('peer','peer_accuracy')
METHODS=('full','personal','early','base')
CREDIT='Bang et al. (2017), Confidence matching in group decision-making. MIT, Copyright (c) 2018 Dan Bang. https://github.com/danbang/article-confidence-matching (experiment 4). New forecasts and aggregate analysis.'


def protocol():
    check(sha((DOCS/'confidence-plan.md').read_bytes())==PLAN)
    return dict(archive=ARCHIVE,plan=PLAN,code=sha(Path(__file__).read_bytes()),
                intervals=sha(Path(stats.__file__).read_bytes()))


def summarize_block(rows,order):
    check(set(rows)==set(range(1,241)) and order in range(1,5))
    conditions={v[0] for v in rows.values()}
    check(len(conditions)==1)
    valid={}
    for i,(condition,confidence,choice,correct,other,other_correct) in rows.items():
        check(condition in range(1,5) and other in range(1,7) and correct in (0,1) and other_correct in (0,1))
        if confidence==0:
            check(choice==1.5)
            continue
        check(confidence in range(1,7) and choice in (1,2))
        valid[i]=(confidence,correct,other,other_correct)
    early=[v for i,v in valid.items() if i<=20]
    late=[v[0] for i,v in valid.items() if i>=121]
    check(early and late)
    m=[fmean(col) for col in zip(*early)]
    x=dict(own=m[0],accuracy=m[1],order=order,peer=m[2],peer_accuracy=m[3])
    return x,dict(key=sha(encode(x)),condition=conditions.pop(),y=fmean(late)),240-len(valid)


def split(raw):
    fields='sbjID session trial condition sbjConfidence sbjChoice sbjAcc otherConfidence otherAcc'.split()
    people=defaultdict(lambda:defaultdict(dict))
    for uid,s,t,*row in zip(*(raw[k].tolist() for k in fields),strict=True):
        check(type(uid) is int and t not in people[uid][s])
        people[uid][s][t]=row
    check(len(people)==38)
    dev,inputs,targets=[],[],[]
    missing=0
    for index,uid in enumerate(sorted(people,key=lambda u:sha(('pf-confidence-v1/'+str(u)).encode()))):
        check(set(people[uid])=={1,2,3,4})
        xs,ys=[],[]
        for order in range(1,5):
            x,y,n=summarize_block(people[uid][order],order)
            missing+=n
            xs.append(x)
            ys.append(y)
        check({r['condition'] for r in ys}=={1,2,3,4})
        if index<19:
            dev.append([xs,ys])
        else:
            inputs.append(xs)
            targets.append(ys)
    return dev,inputs,targets,missing


def prepare(d):
    from scipy.io import loadmat
    check(sha((d/'bang.zip').read_bytes())==ARCHIVE)
    with ZipFile(d/'bang.zip') as z:
        raw=loadmat(BytesIO(z.read('article-confidence-matching-master/Data/exp4-S.mat')),simplify_cells=True)['data']
    dev,x,y,n=split(raw)
    return save(d/'receipt',dict(protocol=protocol(),missing=n,development=save(d/'development',dev),
                inputs=save(d/'inputs',x),targets=save(d/'targets',y)))


def fit(pairs,keys):
    import numpy as np
    X=np.array([[x[k] for k in keys] for x,y in pairs],dtype=float)
    y=np.array([y for x,y in pairs])
    mu,sd=X.mean(0),X.std(0)
    check((sd>0).all())
    Z=(X-mu)/sd
    w=np.linalg.solve(Z.T@Z+10*np.eye(len(keys)),Z.T@(y-y.mean()))/sd
    return dict(bias=float(y.mean()-mu@w),coef=dict(zip(keys,w.tolist())))


def predict(m,x):
    check(set(x)==set(PAST+PARTNER))
    def apply(row):
        y=row['bias']+sum(a*x[k] for k,a in row['coef'].items())
        return min(6.,max(1.,y))
    return dict(full=apply(m['full']),personal=apply(m['personal']),early=x['own'],base=m['base'])


def forecast(d,key):
    rec=read(d/'receipt',key)
    check(rec['protocol']==protocol())
    train=read(d/'development',rec['development'])
    test=read(d/'inputs',rec['inputs'])
    check(len(train)==len(test)==19)
    pairs=[(x,y['y']) for xs,ys in train for x,y in zip(xs,ys,strict=True)]
    weights=dict(personal=fit(pairs,PAST),full=fit(pairs,PAST+PARTNER),base=fmean(y for _,y in pairs))
    return dict(receipt=key,weights=weights,predictions=[[dict(key=sha(encode(x)),p=predict(weights,x))
        for x in person] for person in test])


def contrast(rows,values):
    check(len(rows)==len(values)==4 and {r['condition'] for r in rows}=={1,2,3,4})
    return sum(v if r['condition'] in (2,4) else -v for r,v in zip(rows,values))/2


def interval(values):
    return stats.interval(values,list(range(len(values))))


def score(d,key,lock):
    rec=read(d/'receipt',key)
    check(rec['protocol']==protocol())
    pred=read(d/'predictions',lock)
    check(pred['receipt']==key)
    dev=read(d/'development',rec['development'])
    test=read(d/'inputs',rec['inputs'])
    targets=read(d/'targets',rec['targets'])
    errors=defaultdict(list)
    shifts=defaultdict(list)
    for xs,ys,ps in zip(test,targets,pred['predictions'],strict=True):
        for x,y,p in zip(xs,ys,ps,strict=True):
            check(y['key']==p['key']==sha(encode(x)) and p['p']==predict(pred['weights'],x))
        shifts['observed'].append(contrast(ys,[v['y'] for v in ys]))
        for k in METHODS:
            values=[p['p'][k] for p in ps]
            errors[k].append([a-b['y'] for a,b in zip(values,ys,strict=True)])
            shifts[k].append(contrast(ys,values))
    check(len(shifts['observed'])==19)
    mse={k:[fmean(e*e for e in row) for row in data] for k,data in errors.items()}
    results={k:dict(mse=fmean(mse[k]),mae=fmean(abs(x) for row in errors[k] for x in row),
                    contrast=fmean(shifts[k])) for k in METHODS}
    comparisons={k:interval([a-b for a,b in zip(mse['full'],mse[k])]) for k in METHODS[1:]}
    paired=dev+list(zip(test,targets))
    all_early=interval([contrast(ys,[x['own'] for x in xs]) for xs,ys in paired])
    all_late=interval([contrast(ys,[v['y'] for v in ys]) for xs,ys in paired])
    main=comparisons['personal']
    return dict(protocol=protocol(),credit=CREDIT,receipt=key,forecast=lock,missing=rec['missing'],
                weights=pred['weights'],models=results,comparisons=comparisons,
                observed=interval(shifts['observed']),early=all_early,late=all_late,
                advantage=max(main['interval']+main['leave_one_out'])<0)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('d',type=Path)
    parser.add_argument('--receipt')
    parser.add_argument('--forecast')
    a=parser.parse_args()
    check(not a.forecast or a.receipt)
    if a.forecast:
        print(save(a.d/'score.json',score(a.d,a.receipt,a.forecast)))
    elif a.receipt:
        print(save(a.d/'predictions',forecast(a.d,a.receipt)))
    else:
        print(prepare(a.d))
