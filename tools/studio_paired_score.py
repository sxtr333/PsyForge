"""Reconstruct the frozen predictions before computing joint-session comparisons."""
import argparse
from collections import defaultdict
from itertools import product
from math import ceil, fsum
from pathlib import Path
from statistics import fmean
from tools import studio_paired_choice as exp
from tools.studio_paired_choice import require, read, write, digest, sha, DOCS, binary

CONTRASTS=(('hybrid','joint'),('joint','own'),('own','base'),('hybrid','plain_mix'),
           ('hybrid','qwen'),('qwen','plain'),('hybrid','base'))


def empirical(training,own,other):
    def estimate(sample,prior,weight):
        return (sum(y for _,_,y in sample)+weight*prior)/(len(sample)+weight)
    base=estimate(training,.5,2)
    same=[r for r in training if r[0]==own]
    personal=estimate(same,base,4)
    joint=estimate([r for r in same if r[1]==other],personal,4)
    return dict(base=base,own=personal,joint=joint,repeat=own)


def probabilities(visible,training,forecast):
    cfg=forecast['settings']
    def offline(endpoint):
        if endpoint=='tags':
            return dict(models=[dict(name=cfg['body']['model'],digest=cfg['model_digest'])])
        require(endpoint=='version')
        return dict(version=cfg['ollama'])
    require(cfg==exp.settings(offline))
    requests=set()
    rows=[]
    for item in visible:
        row=empirical(training,binary(item['own']),binary(item['partner']))
        for with_ratings,key,mixed in ((False,'plain','plain_mix'),(True,'qwen','hybrid')):
            request=exp.body(cfg,item,with_ratings)
            stamp=digest([cfg,request])
            requests.add(stamp)
            p=forecast['answers'][stamp]
            require(type(p) in (float,int) and 0<=p<=1 and abs(round(100*p)-100*p)<1e-8)
            row[key]=p
            row[mixed]=.75*row['joint']+.25*p
        rows.append(row)
    require(requests==set(forecast['answers']))
    return rows


def contrast(deltas,labels):
    def groups(key):
        index=defaultdict(list)
        for v,r in zip(deltas,labels,strict=True):
            index[tuple(r[key]) if key=='pair' else r[key]].append(v)
        return [(fsum(v),len(v)) for v in index.values()]
    n=len(deltas)
    total=fsum(deltas)
    blocks=groups('session')
    pairs=groups('pair')
    require(len(blocks)==6 and all(size==2 for _,size in pairs))
    def worst(parts):
        return max((total-v)/(n-size) for v,size in parts)
    boot=sorted(fsum(s for s,_ in part)/sum(k for _,k in part) for part in product(blocks,repeat=6))
    interval=[boot[ceil(len(boot)*p)-1] for p in (.025,.975)]
    high_session=worst(blocks)
    high_pair=worst(pairs)
    return dict(delta=total/n,interval=interval,refit=False,replicates=len(boot),
                worst_session=high_session,worst_pair=high_pair,
                win=sum(d<0 for d in deltas),loss=sum(d>0 for d in deltas),tie=deltas.count(0),
                passes=max(high_session,high_pair,interval[1])<0)


def analyze(visible,labels,pred):
    errors=[{k:(p-y['y'])**2 for k,p in row.items()} for row,y in zip(pred,labels,strict=True)]
    def summarize(indices):
        if len(indices)<10:
            return dict(suppressed=True)
        return dict(n=len(indices),brier={k:fmean(errors[i][k] for i in indices) for k in pred[0]})
    change=[binary(v['own'])!=r['y'] for v,r in zip(visible,labels,strict=True)]
    contrasts={a+'-'+b:contrast([r[a]-r[b] for r in errors],labels) for a,b in CONTRASTS}
    return dict(overall=summarize(range(len(errors))),
                stable=summarize([i for i,v in enumerate(change) if not v]),
                changed=summarize([i for i,v in enumerate(change) if v]),
                comparisons=contrasts)


def reconstruct(folder,receipt,key):
    visible,sealed,manifest=exp.derive(folder/'fields.csv')
    blind=folder/'blind'
    require(digest(manifest)==receipt and read(blind/'receipt.json')==manifest)
    require(digest(read(blind/'visible.json'))==manifest['visible'] and
            digest(read(folder/'sealed.json'))==manifest['sealed'])
    forecast=read(blind/'forecast.json')
    require(digest(forecast)==key and forecast['receipt']==receipt)
    pred=probabilities(visible,sealed['training'],forecast)
    require(len(pred)==manifest['test'])
    stamp=dict(receipt=receipt,forecast=key,program=sha(Path(__file__).read_bytes()),
               manifest=manifest,settings=forecast['settings'],unique=len(forecast['answers']),
               predictions=digest(pred))
    return stamp,visible,sealed['testing'],pred


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('receipt')
    parser.add_argument('forecast')
    parser.add_argument('--score')
    args=parser.parse_args()
    stamp,*data=reconstruct(args.folder,args.receipt,args.forecast)
    if not args.score:
        print(digest(stamp))
    else:
        require(digest(stamp)==args.score)
        result=dict(stamp=stamp,**analyze(*data))
        dest=DOCS/'paired-choice.json'
        if dest.exists():
            require(read(dest)==result)
        else:
            write(dest,result)
        print(digest(result),result['overall'],result['changed'],result['stable'])
        for k,r in result['comparisons'].items():
            print(k,r['delta'],r['interval'],r['passes'])
