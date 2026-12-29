"""Fit day-four calibration, lock day-six predictions and evaluate once."""
import argparse
from pathlib import Path
from statistics import fmean
from tools import studio_recal_inputs as src, studio_helping as old
from tools.studio_recal_inputs import read, sha, check, encode, save

FEATURES=dict(learned=('qwen',),history=old.src.PAST,combined=old.src.PAST+('qwen',))


def version():
    return dict(previous=old.program(),inputs=src.version(),program=sha(Path(__file__).read_bytes()))


def load(root,receipt,qwen):
    folder=root/'blind'
    rec=read(folder/'receipt',receipt)
    check(rec['protocol']==src.version())
    items=read(folder/'inputs',rec['inputs'])
    raw=read(folder/'qwen',qwen)
    settings=raw['settings']
    check(raw['receipt']==receipt and settings['prompt']==src.TASKS and
          settings['model_digest']==src.MODEL and settings['protocol']==src.PLAN and
          settings['body']['options']['seed']==73102)
    info={'4':[],'6':[]}
    for item,p in zip(items,raw['predictions'],strict=True):
        old.src.valid(item['x'])
        check(p['key']==sha(encode(item)) and type(p['p']) in (float,int) and 0<=p['p']<=1)
        info[item['day']].append((p['key'],dict(item['x'],qwen=p['p'])))
    train=[]
    for (key,x),y in zip(info['4'],read(root/'training',rec['training']),strict=True):
        check(y['key']==key and y['y'] in (0,1))
        train.append((x,y['y']))
    check((len(train),len(info['6']))==(327,167))
    return rec,train,info['6'],settings


def probabilities(weights,x):
    out={k:x[k] for k in ('last','personal','qwen')}
    out['base']=weights['base']
    for key,columns in FEATURES.items():
        check(set(weights[key]['coefficients'])==set(columns))
        out[key]=old.predict(weights[key],x)
    return out


def forecast(root,receipt,qwen):
    _,train,test,_=load(root,receipt,qwen)
    weights={k:old.fit(train,fields) for k,fields in FEATURES.items()}
    weights['base']=fmean(y for x,y in train)
    predictions=[dict(key=k,p=probabilities(weights,x)) for k,x in test]
    return dict(version=version(),receipt=receipt,qwen=qwen,weights=weights,predictions=predictions)


def evaluate(ps,ys):
    grouping=dict(person=list(range(len(ys))))
    out=old.scoring.evaluate(ps,ys,grouping)
    main=out['comparisons']['qwen']['person']
    out.update(primary='qwen',advantage=main['interval'][1]<0 and max(main['leave_one_out'])<0,
               confusion={k:old.matrix([p[k] for p in ps],ys) for k in ps[0]},
               combined_vs_history=old.scoring.interval(
                   [(p['combined']-y)**2-(p['history']-y)**2 for p,y in zip(ps,ys,strict=True)],
                   grouping['person']))
    return out


def score(root,receipt,qwen,forecast_key):
    rec,train,test,settings=load(root,receipt,qwen)
    sealed=read(root/'predictions',forecast_key)
    check(sealed['receipt']==receipt and sealed['qwen']==qwen and sealed['version']==version())
    weights=sealed['weights']
    check(weights['base']==fmean(y for _,y in train))
    ps,ys=[],[]
    labels=read(root/'outcomes',rec['outcomes'])
    for (k,x),p,y in zip(test,sealed['predictions'],labels,strict=True):
        check(k==p['key']==y['key'] and p['p']==probabilities(weights,x))
        ps.append(p['p'])
        ys.append(y['y'])
    return dict(**evaluate(ps,ys),weights=weights,version=version(),receipt=receipt,qwen=qwen,
                forecast=forecast_key,settings=settings,training=len(train),credit=old.CREDIT)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('receipt')
    parser.add_argument('qwen')
    parser.add_argument('--score')
    a=parser.parse_args()
    if a.score:
        print(save(a.root/'score.json',score(a.root,a.receipt,a.qwen,a.score)))
    else:
        print(save(a.root/'predictions',forecast(a.root,a.receipt,a.qwen)))
