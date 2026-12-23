"""Blind, second-round choice in Schniter & Shields. Only aggregates can be published."""
import argparse
from collections import defaultdict
import csv
import io
from pathlib import Path
from tools.studio_casino_predict import config, probability, local
from tools.studio_holdout import write, read, require, fields, sha, digest

DOCS=Path(__file__).resolve().parents[1]/'docs/studio/v7'
PLAN='862dd1205e5162d1fa3271c636859dbfb33dac7a903763924fe567ad7a16e719'
SOURCE='0678cc3d565d3a02e4766fedff211cc37b2e0e9d373e41c391466c6f84a56f4c'
MOODS='Afraid Aggravated Angry Appreciative Ashamed Believable Cheerful Compassionate Contemptuous Content Disgusted Embarrassed Guilty Happy Hopeful Proud Regretful Sad Surprised Triumphant'.split()
ACTIONS=['take all','split']
TASK=('Estimate the probability that a human chooses split in round 2 with the same anonymous partner. '
      'Both choose simultaneously. Two splits pay $5 each. Two take alls pay zero each. A lone take all '
      'pays $10 to the taker and zero to the splitter. There are at least two rounds, then a 25% chance '
      'of round 3. If present, ratings are the player’s own feelings after seeing the first result '
      '(1 low to 5 high). Return JSON with an integer percent from 0 to 100 for split. First round: ')


def binary(action):
    require(action in ACTIONS)
    return ACTIONS.index(action)


def inputs(rows):
    by_person=defaultdict(dict)
    matches=defaultdict(set)
    for row in rows:
        key=row['ID']
        pair=row['session'],row['group']
        turn=int(row['round'])
        require(all(pair) and key and turn in (1,2,3) and turn not in by_person[key])
        require(all(r[0]==pair for r in by_person[key].values()))
        matches[pair].add(key)
        # No information about round 3 is used for participant selection or forecasting.
        if turn in (1,2):
            mine=binary(row['option'])
            require(row['other_split'] in ('0','1'))
            moods={k:int(row['option'+k]) for k in MOODS} if turn==1 else {}
            require(all(1<=n<=5 for n in moods.values()))
            by_person[key][turn]=(pair,mine,int(row['other_split']),moods)
    sessions=sorted({s for s,g in matches},key=lambda s:sha(('paired-v1:'+s).encode()))
    require(len(sessions)==8 and len(matches)==48 and len(by_person)==96)
    train=[]
    test=[]
    for pair,people in sorted(matches.items()):
        require(len(people)==2)
        a,b=[by_person[k] for k in sorted(people)]
        for t in (1,2):
            require(t in a and t in b and a[t][1:3]==b[t][1:3][::-1],
                    'Несимметричная или неполная запись пары')
        for person in (a,b):
            _,mine,partner,ratings=person[1]
            y=person[2][1]
            if pair[0] in sessions[:2]:
                train.append((mine,partner,y))
            else:
                item=dict(own=ACTIONS[mine],partner=ACTIONS[partner],ratings=ratings)
                test.append((item,dict(session=pair[0],pair=list(pair),y=y)))
    test.sort(key=lambda t:digest(t[0]))
    require(len({t[1]['session'] for t in test})==6 and train)
    return train,[v for v,_ in test],[y for _,y in test]


def derive(path):
    body=path.read_bytes()
    require(sha(body)==SOURCE and sha((DOCS/'paired-choice-plan.md').read_bytes())==PLAN)
    train,visible,hidden=inputs(csv.DictReader(io.StringIO(body.decode('utf-8-sig'))))
    sealed=dict(training=train,testing=hidden)
    receipt=dict(source=SOURCE,plan=PLAN,program=sha(Path(__file__).read_bytes()),
                 visible=digest(visible),sealed=digest(sealed),training=len(train),test=len(visible))
    return visible,sealed,receipt


def prepare(root):
    visible,sealed,receipt=derive(root/'fields.csv')
    blind=root/'blind'
    blind.mkdir(mode=0o700)
    write(root/'sealed.json',sealed)
    write(blind/'visible.json',visible)
    print(receipt)
    print(write(blind/'receipt.json',receipt))


def settings(api):
    cfg=config(api)
    cfg.update(protocol=PLAN,prompt=TASK)
    cfg['body']['options']['seed']=74529
    return cfg


def body(cfg,item,emotions):
    fields(item,'own partner ratings')
    binary(item['own'])
    binary(item['partner'])
    require(set(item['ratings'])==set(MOODS) and all(type(v) is int and 1<=v<=5 for v in item['ratings'].values()))
    visible=item if emotions else {k:item[k] for k in ('own','partner')}
    from tools.studio_casino_predict import encode
    return dict(cfg['body'],prompt=TASK+encode(visible).decode())


def infer(blind,key,api=local):
    receipt=read(blind/'receipt.json')
    require(digest(receipt)==key and receipt['program']==sha(Path(__file__).read_bytes())
            and not (blind/'sealed.json').exists() and not (blind/'fields.csv').exists())
    visible=read(blind/'visible.json')
    require(digest(visible)==receipt['visible'])
    cfg=settings(api)
    target=blind/'model.json'
    if target.exists():
        require(read(target)==cfg)
    else:
        write(target,cfg)
    outputs={}
    for i,item in enumerate(visible):
        for use in (False,True):
            request=body(cfg,item,use)
            stamp=digest([cfg,request])
            if stamp in outputs:
                continue
            path=blind/(stamp+'.json')
            if not path.exists():
                reply=api('generate',request)
                require(0<reply['prompt_eval_count']<4000)
                write(path,dict(key=stamp,p=probability(reply)))
            entry=read(path)
            require(entry['key']==stamp and type(entry['p']) in (float,int) and 0<=entry['p']<=1)
            outputs[stamp]=entry['p']
        if (i+1)%15==0:
            print(i+1,flush=True)
    require(settings(api)==cfg)
    result=dict(receipt=key,settings=cfg,answers=outputs)
    print(len(outputs),'unique')
    print(write(blind/'forecast.json',result))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=('prepare','infer'))
    parser.add_argument('folder',type=Path)
    parser.add_argument('--key')
    args=parser.parse_args()
    if args.stage=='prepare':
        prepare(args.folder)
    else:
        infer(args.folder,args.key)
