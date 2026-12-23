"""Held-out decisions in independent ten-person sessions, Drouvelis & Pearce."""
import argparse
from collections import defaultdict
from pathlib import Path
from tools import studio_paired_choice as exp, studio_paired_score as first
from tools.studio_holdout import write,read,sha,require,digest
from tools.studio_casino_predict import encode,local,probability

DOCS=exp.DOCS
PLAN='1d71708441bed2b1e0a05501a8038bacb026cf7de5f01613b166d2e465f002fd'
DESIGN='5930f1a96d74bec78169c558be494abbc4bd48211127ca082f34eadbdcad9c8d'
SOURCE='1cc9a4f68a51992808d966b118226bb5a66ee3ee6054843a132157df8eeb1985'
TASK=('Estimate the probability that a human chooses cooperate in period 2 with the same anonymous partner. '
      'Both choose simultaneously. Two cooperators earn 48 each, two defectors earn 25 each. A lone '
      'defector earns 50 and the cooperator earns 12. Each period is followed by another with probability '
      '0.75. Both saw the previous choices. Return JSON with an integer percent from 0 to 100 for '
      'cooperate. First period: ')
COLUMNS='Session Period Subject Group practiceperiod otherleft left sessionid ID game part'.split()
ACTIONS=['defect','cooperate']


def extract(rows):
    people=defaultdict(dict)
    group=defaultdict(set)
    blocks=defaultdict(set)
    for r in rows:
        if r['part']!=2:
            continue
        require(all(int(r[c])==r[c] for c in COLUMNS if c!='Session'))
        sid=int(r['sessionid'])
        key=int(r['ID'])
        block=r['Session']
        n=r['Period']
        require(n not in people[key] and r['left'] in (0,1) and r['otherleft'] in (0,1))
        people[key][n]=r
        group[sid].add(key)
        blocks[sid].add(block)
    require(len(group)==26 and len(people)==260 and all(len(g)==10 for g in group.values()))
    require(all(len(s)==1 for s in blocks.values()))
    cases={}
    pairs=defaultdict(list)
    for key,history in people.items():
        require(len({(r['sessionid'],r['Subject']) for r in history.values()})==1)
        periods=sorted(n for n,v in history.items() if v['practiceperiod']==2)
        if not periods:
            continue
        n=periods[0]
        require(n-1 in history)
        r,s=history[n-1],history[n]
        require(r['practiceperiod']==1 and r['game']==s['game'])
        sid=int(s['sessionid'])
        for t in (n-1,n):
            pairs[sid,t,history[t]['Group']].append(key)
        cases[key]=(sid,n,r,s)
    for (sid,t,g),keys in pairs.items():
        require(len(keys)==2)
        a,b=[people[k][t] for k in keys]
        require(a['left']==b['otherleft'] and b['left']==a['otherleft'])
    sessions=sorted({r[0] for r in cases.values()},key=lambda s:sha(('repeat-v1:'+str(s)).encode()))
    require(len(sessions)>=18)
    train=[]
    tests=[]
    in_train=set()
    for key,(sid,n,r,s) in cases.items():
        require(sorted(pairs[sid,n-1,r['Group']])==sorted(pairs[sid,n,s['Group']]))
        mine,other=int(r['left']),int(r['otherleft'])
        if sid in sessions[:8]:
            train.append((mine,other,int(s['left'])))
            in_train.add(s['Session'])
        else:
            tests.append((dict(own=ACTIONS[mine],partner=ACTIONS[other]),
                          dict(session=sid,block=s['Session'],pair=[sid,n,int(s['Group'])],y=int(s['left']))))
    tests.sort(key=lambda t:digest(t[0]))
    return [v for v,_ in tests],dict(training=train,testing=[y for _,y in tests],blocks=sorted(in_train))


def derive(path):
    import pandas
    require(sha(path.read_bytes())==SOURCE)
    for suffix,key in [('plan',PLAN),('design',DESIGN)]:
        require(sha((DOCS/('paired-repeat-'+suffix+'.md')).read_bytes())==key)
    raw=pandas.read_stata(path,columns=COLUMNS,convert_categoricals=False)
    visible,sealed=extract(raw.to_dict('records'))
    proof=dict(source=SOURCE,plan=PLAN,design=DESIGN,
               scripts={x.name:sha(x.read_bytes()) for x in map(Path,(__file__,first.__file__,exp.__file__))},
               visible=digest(visible),sealed=digest(sealed),training=len(sealed['training']),test=len(visible),
               missed=260-len(sealed['training'])-len(visible))
    return visible,sealed,proof


def prepare(root):
    visible,sealed,proof=derive(root/'cleandata.dta')
    blind=root/'repeat'
    blind.mkdir(mode=0o700)
    write(root/'outcomes.json',sealed)
    write(blind/'visible.json',visible)
    print(proof)
    print(write(blind/'receipt.json',proof))


def config(api):
    cfg=exp.settings(api)
    return dict(cfg,protocol=PLAN,prompt=TASK)


def requests(visible,cfg):
    items={}
    for v in visible:
        require(set(v)=={'own','partner'} and all(k in ACTIONS for k in v.values()))
        items[digest(v)]=dict(cfg['body'],prompt=TASK+encode(v).decode())
    return items


def infer(blind,key,api=local):
    receipt=read(blind/'receipt.json')
    visible=read(blind/'visible.json')
    require(digest(receipt)==key and digest(visible)==receipt['visible'])
    require(receipt['scripts'][Path(__file__).name]==sha(Path(__file__).read_bytes()))
    cfg=config(api)
    answers={}
    for stamp,body in requests(visible,cfg).items():
        reply=api('generate',body)
        require(0<reply['prompt_eval_count']<4000)
        answers[stamp]=probability(reply)
    require(config(api)==cfg)
    print(write(blind/'forecast.json',dict(receipt=key,settings=cfg,answers=answers)))


def probabilities(visible,training,record):
    cfg=record['settings']
    def offline(endpoint):
        if endpoint=='tags':
            return dict(models=[dict(name=cfg['body']['model'],digest=cfg['model_digest'])])
        require(endpoint=='version')
        return dict(version=cfg['ollama'])
    require(config(offline)==cfg and set(record['answers'])==set(requests(visible,cfg)))
    predictions=[]
    for v in visible:
        p=record['answers'][digest(v)]
        require(type(p) in (float,int) and 0<=p<=1 and abs(round(p*100)-p*100)<1e-8)
        row=first.empirical(training,ACTIONS.index(v['own']),ACTIONS.index(v['partner']))
        predictions.append(dict(row,qwen=p,hybrid=.75*row['joint']+.25*p))
    return predictions


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['prepare','infer'])
    parser.add_argument('directory',type=Path)
    parser.add_argument('--key')
    args=parser.parse_args()
    if args.stage=='prepare':
        prepare(args.directory)
    else:
        infer(args.directory,args.key)
