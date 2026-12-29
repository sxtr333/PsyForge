"""One real-life report per person. The local model sees only past numeric summaries."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import fmean
from tools import studio_casino_predict as llm
from tools.studio_learning_inputs import read, MODEL, DOCS
from tools.studio_cooperation import sha, encode, check, save

PLAN = '97a23b935a034d6874632975dd2a5b4594cb2fa2fdc658ba1cb1165bfffee22e'
SOURCE = '4c3512a556b44b5af29619b1561c3942df5ab7532937f261e390bff5f5c5a7e7'
PAST = ('personal','recent','last','count','same_slot')
CONTEXT = ('social_binary','freetime')
MOOD = ('stressed','valence_mood','calmness_mood','energy_mood')
TASK = ('Estimate the percent probability of an adult reporting at the next survey that they helped '
        'or supported anyone since this survey. During COVID restrictions there are five surveys per day. '
        'The person just completed survey 3 of day 7. personal is their prior fraction of help reports, '
        'recent covers the last three, last is the latest response, count is the number of responses, '
        'same_slot is the smoothed prior rate for survey 4. social_binary and freetime are latest social '
        'contact and free time indicators. Higher ratings out of 100 mean more stress, positive mood, '
        'calm and energy respectively. Return JSON with integer percent from 0 to 100. Data: ')


def version():
    check(sha((DOCS/'helping-plan.md').read_bytes()) == PLAN)
    return dict(source=SOURCE, plan=PLAN, script=sha(Path(__file__).read_bytes()))


def valid(item):
    check(set(item) == set(PAST+CONTEXT+MOOD))
    check(all(type(v) in (int,float) and 0 <= v <= 100 for v in item.values()))
    check(all(item[k] in (0,1) for k in ('last',*CONTEXT)) and
          all(item[k] <= 1 for k in ('personal','recent','same_slot')))
    check(type(item['count']) is int and 6 <= item['count'] <= 33)


def features(history):
    check(all(1 <= n <= 33 for n in history))
    codes = {n:int(row['helping_binary']) for n,row in sorted(history.items())
             if row['helping_binary'] != 'NA'}
    check(set(codes.values()) <= {0,1})
    if len(codes)<6 or len({(n-1)//5 for n in codes})<3:
        return None
    values = list(codes.values())
    last = history[33]
    if any(last[k]=='NA' for k in CONTEXT+MOOD):
        return None
    same = [v for i,v in codes.items() if i%5 == 4]
    personal = fmean(values)
    x = dict(personal=personal, recent=fmean(values[-3:]), last=codes[33], count=len(values),
             same_slot=(sum(same)+2*personal)/(len(same)+2),
             **{k:float(last[k]) for k in CONTEXT+MOOD})
    valid(x)
    return x


def split(rows):
    people = defaultdict(dict)
    for row in rows:
        uid = row['id']
        n = int(row['counter'])
        day, beep = int(row['day']), int(row['beep'])
        check(1 <= day <= 7 and 1 <= beep <= 5 and n == 5*(day-1)+beep)
        check(uid and n not in people[uid])
        people[uid][n] = row
    missing = Counter()
    eligible = []
    for uid, history in people.items():
        if any(i not in history or history[i]['helping_binary']=='NA' for i in (33,34)):
            missing['response'] += 1
            continue
        if not float(history[33]['ema_time']) < float(history[34]['ema_time']):
            missing['order'] += 1
            continue
        prior = {i:r for i,r in history.items() if i<34}
        item = features(prior)
        if item is None:
            missing['prior_or_state'] += 1
            continue
        y = int(history[34]['helping_binary'])
        check(y in (0,1))
        eligible.append((sha(('helping-v1:'+uid).encode()),item,y))
    eligible.sort(key=lambda r:r[0])
    n = len(eligible)//2
    train = [[x,y] for _,x,y in eligible[:n]]
    test = [x for _,x,_ in eligible[n:]]
    outcomes = [dict(key=sha(encode(x)),y=y) for _,x,y in eligible[n:]]
    return train,test,outcomes,dict(total=len(people),excluded=dict(missing),training=n,test=len(test))


def prepare(root):
    path = root/'helping.tsv'
    check(sha(path.read_bytes())==SOURCE)
    with path.open() as fp:
        train,test,outcomes,counts = split(csv.DictReader(fp,delimiter='\t'))
    check(counts['total']==803 and counts['test']>=10)
    folder = root/'blind'
    folder.mkdir(mode=0o700)
    manifest = dict(protocol=version(), counts=counts, training=save(root/'training',train),
                    inputs=save(folder/'inputs',test), outcomes=save(root/'outcomes',outcomes))
    print(counts)
    return save(folder/'receipt',manifest)


def infer(folder,key,api=llm.local):
    manifest = read(folder/'receipt',key)
    check(manifest['protocol']==version())
    items = read(folder/'inputs',manifest['inputs'])
    settings = llm.config(api)
    check(settings['model_digest']==MODEL)
    settings.update(prompt=TASK,protocol=PLAN)
    settings['body']['options']['seed']=73102
    out = []
    for i,item in enumerate(items):
        valid(item)
        body = dict(settings['body'],prompt=TASK+encode(item).decode())
        file = folder/sha(encode([settings,body]))
        if not file.exists():
            reply = api('generate',body)
            check(0 < reply['prompt_eval_count'] < 4000)
            save(file,llm.probability(reply))
        value = json.loads(file.read_bytes())
        check(type(value) in (float,int) and 0 <= value <= 1)
        out.append(dict(key=sha(encode(item)),p=value))
        if i%50==0:
            print(i+1,flush=True)
    check(llm.config(api)['model_digest']==MODEL)
    return save(folder/'qwen',dict(receipt=key,settings=settings,predictions=out))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['prepare','infer'])
    parser.add_argument('directory', type=Path)
    parser.add_argument('--receipt')
    a=parser.parse_args()
    print(prepare(a.directory) if a.stage=='prepare' else infer(a.directory,a.receipt))
