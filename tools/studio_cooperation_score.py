"""Only run after the predictions have been sealed. Publish aggregates only."""
from collections import defaultdict
import argparse
import json
from pathlib import Path
import random
from statistics import mean

from tools.studio_cooperation import PLAN,SOURCE,save,check,sha,encode,group


def estimate(blocks):
    check(len(blocks)==30)
    total=sum(x for x,n in blocks)
    size=sum(n for x,n in blocks)
    rng=random.Random(73046)
    samples=[]
    for _ in range(5000):
        batch=rng.choices(blocks,k=len(blocks))
        samples.append(sum(x for x,n in batch)/sum(n for x,n in batch))
    samples.sort()
    leave=[(total-x)/(size-n) for x,n in blocks]
    return dict(delta=total/size,interval=[samples[125],samples[4874]],
                leave_one_out=[min(leave),max(leave)],superior=samples[4874]<0 and max(leave)<0)


def analyse(visible,hidden,forecasts):
    dev=[x for x in hidden if not x['test']]
    test=[x for x in hidden if x['test']]
    groups={x['session'] for x in test}
    check(len(groups)==30 and len({x['session'] for x in dev})==15 and
          not any(x['session'] in groups for x in dev))
    base=mean(x['y'] for x in dev)
    losses=defaultdict(list)
    differences=defaultdict(lambda:defaultdict(list))
    strata=defaultdict(list)
    for item,label,pred in zip(visible,test,forecasts,strict=True):
        check(sha(encode(item))==label['key']==pred['key'] and
              label['game']==group(item['S'],item['T']))
        h=item['history']
        y=label['y']
        p=pred['history']
        game=[x['y'] for x in dev if x['game']==label['game']]
        estimates=dict(history=p,situation=pred['situation'],frequency=base,
                       game=mean(game) if game else base,personal=mean(x[2]=='C' for x in h),
                       last=int(h[-1][2]=='C'))
        for k,q in estimates.items():
            check(0<=q<=1)
            loss=(q-y)**2
            losses[k].append(loss)
            if k!='history':
                differences[k][label['session']].append((p-y)**2-loss)
        for tag in ('game '+label['game'],'outcome '+str(y),'bin '+str(min(4,int(p*5)))):
            strata[tag].append((p,y))
    return dict(brier={k:mean(v) for k,v in losses.items()},
                compared={k:estimate([(sum(v[g]),len(v[g])) for g in sorted(groups)])
                          for k,v in differences.items()},
                errors={k:dict(n=len(v),forecast=mean(p for p,y in v),observed=mean(y for p,y in v),
                           brier=mean((p-y)**2 for p,y in v)) for k,v in sorted(strata.items())})


def score(root,key,receipt):
    def read(path,expected):
        data=path.read_bytes()
        check(sha(data)==expected,'Изменена контрольная сумма')
        return json.loads(data)
    folder=root/'blind'
    manifest=read(folder/'receipt',receipt)
    sealed=read(folder/'sealed',key)
    check(sealed['receipt']==receipt and manifest['plan']==PLAN==sealed['settings']['protocol'])
    check(manifest['source']==SOURCE and manifest['script']==sha(Path(__file__).with_name('studio_cooperation.py').read_bytes()))
    inputs=read(folder/'inputs',manifest['inputs'])
    hidden=read(root/'labels',manifest['labels'])
    result=analyse(inputs,hidden,sealed['predictions'])
    return dict(**result,forecast=key,receipt=receipt,manifest=manifest,settings=sealed['settings'],
                scorer=sha(Path(__file__).read_bytes()),license='CC BY-SA 4.0',
                attribution='Poncela-Casasnovas et al., https://zenodo.org/records/1127154, derived round 10 aggregates')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('key')
    parser.add_argument('receipt')
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    result=score(args.directory,args.key,args.receipt)
    print(save(args.output,result))
    print(result['brier'],result['compared'])
