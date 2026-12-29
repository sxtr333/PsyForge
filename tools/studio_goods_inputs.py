"""Public goods, P condition. The local generator needs the six-round file only."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from zipfile import ZipFile
from tools import studio_casino_predict as local_model
from tools.studio_cooperation import check, encode, sha, save
from tools.studio_learning_inputs import read, DOCS
from tools.studio_trajectories import answer

ARCHIVE = 'eb78d1128787355734ce05db8a9e0912a6eec5637adf00d278917f5a9dc4b2b0'
PLAN = '84d15322a689ba9aefd4c7800a3dd1ded72a52e023cba1740ccd58c16f124c43'
TASK = ('Четыре участника играют 10 раундов с общим фондом. Каждый раз каждый одновременно '
        'вкладывает от 0 до 20 жетонов, остаток оставляет себе. Каждый получает 0,4 от суммы '
        'вкладов. После этого можно штрафовать других за свой счёт. Один полученный штрафной '
        'балл уменьшает выигрыш на три жетона. Предскажи, как изменится вклад указанного человека '
        'в седьмом раунде относительно шестого. Данные по раундам [свой вклад, вклады остальных, '
        'полученные штрафные баллы]. Выбери один code: 0 уменьшит, 1 оставит прежним, 2 увеличит.')


def version():
    check(sha((DOCS/'goods-plan.md').read_bytes()) == PLAN)
    return dict(archive=ARCHIVE,plan=PLAN,reader=sha(Path(__file__).read_bytes()),
                client=sha(Path(local_model.__file__).read_bytes()))


def change(x,y):
    return 1+(y>x)-(y<x)


def extract(rows):
    rounds = defaultdict(lambda:defaultdict(list))
    owner = {}
    for row in rows:
        if row['p'] != 'P-experiment':
            continue
        i = int(row['period'])
        if i > 7:
            continue
        check(1<=i<=7)
        city,subject = row['city'],row['subjectid']
        for col in ('sessionid','groupid','mgroupid','subjectid'):
            check(owner.setdefault((col,row[col]),city)==city)
        own = int(row['senderscontribution'])
        check(0<=own<=20)
        if i==7:
            rounds[city,subject][i].append(own)
        else:
            peer,received = int(row['otherscontribution']),int(row['recpun'])
            check(0<=peer<=20 and 0<=received<=30)
            rounds[city,subject][i].append((own,peer,received))
    cities = sorted({c for c,u in rounds},key=lambda c:sha(('pf-goods-v1/'+c).encode()))
    check(len(rounds)==1120 and len(cities)==16)
    x,dev,test = [],[],[]
    for c,u in sorted(rounds,key=lambda k:sha(encode(k))):
        rows = rounds[c,u]
        past = []
        for i in range(1,7):
            check(len(rows[i])==3)
            own,others,penalty = zip(*rows[i])
            check(len(set(own))==len(set(penalty))==1)
            past.append([own[0],sorted(others),penalty[0]])
        check(len(rows[7])==3 and len(set(rows[7]))==1)
        x.append(past)
        group=cities.index(c)
        target=dict(i=len(x)-1,group=group,y=change(past[-1][0],rows[7][0]))
        (dev if group<8 else test).append(target)
    return x,dev,test


def prepare(d):
    check(sha((d/'original.zip').read_bytes())==ARCHIVE)
    with ZipFile(d/'original.zip') as z:
        raw=z.read('HerrmannThoeniGaechterDATA.csv').decode('utf-8-sig').splitlines()
    x,dev,test=extract(csv.DictReader(raw[3:]))
    rec=dict(version=version(),inputs=save(d/'inputs',x),train=save(d/'train',dev),
             targets=save(d/'targets',test),sizes=[len(dev),len(test)])
    return save(d/'receipt',rec)


def request(past):
    check(type(past) is list and len(past)==6)
    for a,b,c in past:
        check(type(b) is list and len(b)==3 and all(type(v) is int and 0<=v<=20 for v in [a,*b]))
        check(type(c) is int and 0<=c<=30)
    return dict(model=local_model.MODEL,stream=False,system=TASK,prompt=encode(past).decode(),
                format=dict(type='object',properties=dict(code=dict(type='integer',enum=[0,1,2])),
                            required=['code'],additionalProperties=False),
                options=dict(seed=73042,temperature=0,num_ctx=4096,num_predict=24),keep_alive='90s')


def generate(d,key,api=local_model.local):
    rec=read(d/'receipt',key)
    check(rec['version']==version())
    past=read(d/'inputs',rec['inputs'])
    def identity():
        matches=[m['digest'] for m in api('tags')['models'] if m['name']==local_model.MODEL]
        check(len(matches)==1)
        return dict(ollama=api('version')['version'],weights=matches[0],receipt=key)
    stamp=identity()
    cache=d/'responses'
    cache.mkdir(exist_ok=True,mode=0o700)
    if not (cache/'version').exists():
        check(not any(cache.iterdir()))
        save(cache/'version',stamp)
    check((cache/'version').read_bytes()==encode(stamp))
    codes=[]
    for i,x in enumerate(past):
        req=request(x)
        digest=sha(encode(req))
        path=cache/str(i)
        if not path.exists():
            code=answer(api('generate',req),local_model.MODEL)
            check(0<=code<3)
            save(path,dict(prompt=digest,code=code))
        row=json.loads(path.read_bytes())
        check(row['prompt']==digest and type(row['code']) is int and 0<=row['code']<3)
        codes.append(row['code'])
        if (i+1)%100==0:
            print(i+1,flush=True)
            check(identity()==stamp)
    check(identity()==stamp)
    return save(d/'qwen',dict(version=stamp,codes=codes))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('d',type=Path)
    p.add_argument('--receipt')
    a=p.parse_args()
    print(generate(a.d,a.receipt) if a.receipt else prepare(a.d))
