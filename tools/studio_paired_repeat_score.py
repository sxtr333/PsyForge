"""One prediction per person. Participant pairs stay inside their session."""
import argparse
from collections import defaultdict
from math import fsum
from pathlib import Path
from random import Random
from statistics import fmean
from tools import studio_paired_repeat as ex
from tools.studio_holdout import write,read,sha,require,digest

CONTRASTS=(('joint','own'),('joint','base'),('joint','repeat'),('joint','qwen'),
           ('joint','hybrid'),('hybrid','base'))


def cluster(delta,labels,column):
    buckets=defaultdict(list)
    for d,r in zip(delta,labels,strict=True):
        buckets[r[column]].append(d)
    blocks=[(fsum(v),len(v)) for k,v in sorted(buckets.items())]
    require(len(blocks)>=2)
    rng=Random(74530)
    def draw():
        sample=rng.choices(blocks,k=len(blocks))
        return fsum(x for x,_ in sample)/sum(n for _,n in sample)
    sims=sorted(draw() for _ in range(10000))
    total=fsum(delta)
    return dict(n=len(delta),groups=len(blocks),delta=fmean(delta),interval=[sims[249],sims[9749]],
                worst_session=max((total-x)/(len(delta)-n) for x,n in blocks),
                descriptive=len(blocks)<10)


def compare(delta,labels):
    out=cluster(delta,labels,'session')
    total=fsum(delta)
    pairs=defaultdict(list)
    for n,r in zip(delta,labels,strict=True):
        pairs[tuple(r['pair'])].append(n)
    require(all(len(p)==2 for p in pairs.values()))
    worst=max((total-fsum(p))/(len(delta)-2) for p in pairs.values())
    return dict(out,worst_pair=worst,win=sum(d<0 for d in delta),loss=sum(d>0 for d in delta),
                tie=delta.count(0),passes=not out['descriptive'] and
                max(worst,out['interval'][1],out['worst_session'])<0)


def analyze(visible,sealed,pred):
    labels=sealed['testing']
    errors=[{k:(p-y['y'])**2 for k,p in row.items()} for row,y in zip(pred,labels,strict=True)]
    def summarize(indices):
        if len(indices)<10:
            return dict(suppressed=True)
        return dict(n=len(indices),brier={k:fmean(errors[i][k] for i in indices) for k in pred[0]})
    change=[ex.ACTIONS.index(v['own'])!=r['y'] for v,r in zip(visible,labels,strict=True)]
    contrasts={a+'-'+b:compare([r[a]-r[b] for r in errors],labels) for a,b in CONTRASTS}
    delta=[r['joint']-r['own'] for r in errors]
    overlap=set(sealed['blocks']).intersection(r['block'] for r in labels)
    remaining=[i for i,r in enumerate(labels) if r['block'] not in overlap]
    isolated=(cluster([delta[i] for i in remaining],[labels[i] for i in remaining],'block')
              if len({labels[i]['block'] for i in remaining})>1 else None)
    return dict(overall=summarize(range(len(errors))),
                stable=summarize([i for i,v in enumerate(change) if not v]),
                changed=summarize([i for i,v in enumerate(change) if v]),
                comparisons=contrasts,broader=cluster(delta,labels,'block'),
                overlaps=len(overlap),isolated=isolated)


def reconstruct(folder,receipt,key):
    visible,sealed,manifest=ex.derive(folder/'cleandata.dta')
    blind=folder/'repeat'
    require(digest(manifest)==receipt and read(blind/'receipt.json')==manifest)
    require(digest(read(blind/'visible.json'))==manifest['visible'] and
            digest(read(folder/'outcomes.json'))==manifest['sealed'])
    forecast=read(blind/'forecast.json')
    require(digest(forecast)==key and forecast['receipt']==receipt)
    pred=ex.probabilities(visible,sealed['training'],forecast)
    stamp=dict(receipt=receipt,forecast=key,program=sha(Path(__file__).read_bytes()),
               manifest=manifest,settings=forecast['settings'],unique=len(forecast['answers']),
               predictions=digest(pred))
    return stamp,visible,sealed,pred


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
        dest=ex.DOCS/'paired-repeat.json'
        if dest.exists():
            require(read(dest)==result)
        else:
            write(dest,result)
        print(digest(result),result['overall'],result['changed'],result['stable'])
        for k,r in result['comparisons'].items():
            print(k,r['delta'],r['interval'],r['passes'])
        print(result['broader'],result['overlaps'],result['isolated'])
