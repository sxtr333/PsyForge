"""Transfer calibration across disjoint survey participants and days."""
import argparse
import csv
from collections import defaultdict
import json
from pathlib import Path
from tools import studio_helping_inputs as src
from tools.studio_helping_inputs import llm, MODEL, DOCS, read, check, save, sha, encode

PLAN='69eac54e3c979506337d7dfeab92c9046bb9c35712dc311b170dc217d88154f2'
TASKS={str(d):src.TASK.replace('day 7.',f'day {d}.') for d in (4,6)}


def version():
    check(sha((DOCS/'recal-plan.md').read_bytes())==PLAN)
    return dict(previous=src.version(),plan=PLAN,script=sha(Path(__file__).read_bytes()))


def partition(rows):
    people=defaultdict(dict)
    for r in rows:
        n=int(r['counter'])
        check(n==5*(int(r['day'])-1)+int(r['beep']) and 1<=n<=35)
        h=people[r['id']]
        check(r['id'] and n not in h)
        h[n]=r
    inputs,train,test=[],[],[]
    for uid in sorted(people,key=lambda u:sha(('recal-v1:'+u).encode())):
        history=people[uid]
        available={n for n,r in history.items() if r['helping_binary']!='NA'}
        target=19 if {33,34}<=available else 29
        if not {target-1,target}<=available:
            continue
        # Shift by whole days to reuse the original extractor ending at 33.
        past={n+34-target:r for n,r in history.items() if n<target}
        x=src.features(past)
        if x is None:
            continue
        ts=[24*((i-1)//5)+float(history[i]['ema_time']) for i in sorted(available) if i<=target]
        check(all(a<b for a,b in zip(ts,ts[1:])))
        item=dict(day=str((target+1)//5),x=x)
        y=int(history[target]['helping_binary'])
        check(y in (0,1))
        (train if target==19 else test).append(dict(key=sha(encode(item)),y=y))
        inputs.append(item)
    return inputs,train,test


def prepare(path,root):
    check(sha(path.read_bytes())==src.SOURCE)
    with path.open() as f:
        items,train,test=partition(csv.DictReader(f,delimiter='\t'))
    check((len(train),len(test))==(327,167))
    folder=root/'blind'
    folder.mkdir(mode=0o700)
    manifest=dict(protocol=version(),inputs=save(folder/'inputs',items),
                  training=save(root/'training',train),outcomes=save(root/'outcomes',test))
    return save(folder/'receipt',manifest)


def infer(folder,key,api=llm.local):
    rec=read(folder/'receipt',key)
    check(rec['protocol']==version())
    items=read(folder/'inputs',rec['inputs'])
    settings=llm.config(api)
    check(settings['model_digest']==MODEL)
    settings.update(prompt=TASKS,protocol=PLAN)
    settings['body']['options']['seed']=73102
    out=[]
    for i,item in enumerate(items):
        src.valid(item['x'])
        body=dict(settings['body'],prompt=TASKS[item['day']]+encode(item['x']).decode())
        file=folder/sha(encode([settings,body]))
        if not file.exists():
            reply=api('generate',body)
            check(0<reply['prompt_eval_count']<4000)
            save(file,llm.probability(reply))
        value=json.loads(file.read_bytes())
        check(type(value) in (float,int) and 0<=value<=1)
        out.append(dict(key=sha(encode(item)),p=value))
        if i%100==0:
            print(i+1,flush=True)
    check(llm.config(api)['model_digest']==MODEL)
    return save(folder/'qwen',dict(receipt=key,settings=settings,predictions=out))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    stage=parser.add_mutually_exclusive_group(required=True)
    stage.add_argument('--source',type=Path)
    stage.add_argument('--infer')
    args=parser.parse_args()
    print(prepare(args.source,args.root) if args.source else infer(args.root/'blind',args.infer))
