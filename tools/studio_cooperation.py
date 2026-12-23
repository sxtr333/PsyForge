"""Dr Brain: separate the recorded actions from the minimal inputs to local Qwen."""
import argparse
from collections import Counter, defaultdict
import csv
import io
import json
from pathlib import Path
import random
from statistics import mean

from tools.studio_casino_predict import local, encode, sha, probability, config

PLAN='fa5dd720cd8e640d905143ddb48832b00e25575c413412b1d1e317e8a68c39e6'
SOURCE='c63b99ba7554908e54393eb9f8267a98de1a3d9bdd123a77f60f2b2122236013'
PROMPT="""Estimate the probability in integer percent that a human player chooses C in round 10 of a sequence of simultaneous decisions with changing partners. Mutual C gives 10 points each, mutual D gives 5 each. A lone C gets S, a lone D gets T. If provided, history is chronological [S,T,own action,partner action] for the first 9 rounds. Consider the player's past behavior when available. Output only JSON with percent for C. Current round and any history: """


def check(ok,why='Ошибка протокола'):
    if not ok:
        raise ValueError(why)


def save(path,data):
    with path.open('xb') as f:
        f.write(encode(data))
    return sha(encode(data))


def group(s,t):
    return str((s>5)-(s<5))+','+str((t>10)-(t<10))


def extract(rows,groups=45,train=15):
    people=defaultdict(dict)
    sessions=set()
    pairs=defaultdict(Counter)
    dummy=0
    for row in rows:
        u=row['User_ID']
        g,n,s,t=(int(row[k]) for k in ('Experiment_number','Round_number','S','T'))
        sessions.add(g)
        a,b=row['Action'],row['Opponent_Action']
        check(a in ('','C','D') and b in ('','C','D'))
        check(n not in people[u] and all(x[0]==g for x in people[u].values()),'Повтор участника')
        people[u][n]=(g,s,t,a,b)
        if row['Opponent_ID']=='Dummy':
            dummy+=1
        else:
            pairs[g,n,s,t][a,b]+=1
    check(len(sessions)==groups)
    first=set(sorted(sessions)[:train])
    counts=Counter()
    for block in pairs.values():
        size=sum(block.values())
        if size%2:
            counts['unmatched_block_rows']+=size
            continue
        for (a,b),number in block.items():
            check(number==block[b,a] and (a!=b or number%2==0),'Нарушена симметрия наблюдаемой пары')
        counts['pair_rows' if size==2 else 'aggregate_rows']+=size
    visible,hidden=[],[]
    for person in people.values():
        if not all(i in person and all(person[i][-2:]) for i in range(1,11)):
            counts['excluded']+=1
            continue
        g,s,t,a,_=person[10]
        item=dict(S=s,T=t,history=[list(person[i][1:]) for i in range(1,10)])
        key=sha(encode(item))
        if g not in first:
            visible.append(item)
        hidden.append(dict(session=g,test=g not in first,key=key,game=group(s,t),y=int(a=='C')))
    check({x['session'] for x in hidden}==sessions)
    return visible,hidden,dict(counts,participants=len(people),dummy_rows=dummy,
                               development=len(hidden)-len(visible),test=len(visible))


def prepare(root):
    source=(root/'decisions.csv').read_bytes()
    check(sha(source)==SOURCE)
    visible,hidden,info=extract(csv.DictReader(io.StringIO(source.decode())))
    blind=root/'blind'
    blind.mkdir(mode=0o700)
    receipt=dict(source=SOURCE,plan=PLAN,counts=info,inputs=save(blind/'inputs',visible),
                 labels=save(root/'labels',hidden),script=sha(Path(__file__).read_bytes()))
    print(info,save(blind/'receipt',receipt))


def infer(folder,key,api=local):
    receipt=(folder/'receipt').read_bytes()
    check(sha(receipt)==key)
    manifest=json.loads(receipt)
    data=(folder/'inputs').read_bytes()
    check(sha(data)==manifest['inputs'] and manifest['script']==sha(Path(__file__).read_bytes()))
    settings=config(api)
    settings.update(protocol=PLAN,prompt=PROMPT)
    settings['body']['options']['seed']=73045
    results=[]
    for i,item in enumerate(json.loads(data)):
        check(set(item)=={'S','T','history'} and len(item['history'])==9)
        check(all(len(x)==4 and x[2] in ('C','D') and x[3] in ('C','D') for x in item['history']))
        row=dict(key=sha(encode(item)))
        for arm in ('history','situation'):
            visible=item if arm=='history' else dict(S=item['S'],T=item['T'])
            body=dict(settings['body'],prompt=PROMPT+encode(visible).decode())
            path=folder/sha(encode([body,settings]))
            if not path.exists():
                reply=api('generate',body)
                check(0<reply['prompt_eval_count']<4000)
                save(path,probability(reply))
            p=json.loads(path.read_bytes())
            check(type(p) in (int,float) and 0<=p<=1)
            row[arm]=p
        results.append(row)
        if i%50==0:
            print(i+1,flush=True)
    check(config(api)['model_digest']==settings['model_digest'])
    print(save(folder/'sealed',dict(receipt=key,settings=settings,predictions=results)))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=('prepare','infer'))
    parser.add_argument('directory',type=Path)
    parser.add_argument('--key')
    args=parser.parse_args()
    check(sha(Path('docs/studio/v7/cooperation-plan.md').read_bytes())==PLAN)
    if args.stage=='prepare':
        prepare(args.directory)
    else:
        infer(args.directory,args.key)
