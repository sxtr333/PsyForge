"""Read-only re-evaluation of public voting records, without revealing accounts."""
from collections import Counter, defaultdict
from datetime import datetime
import argparse
from gzip import open as gunzip
from hashlib import sha256
import json
from math import log1p
from pathlib import Path
from statistics import fmean

from tools.studio_learning_verify import require, load, token, compare, summarize
from tools.studio_helping_verify import check_fit, probability

RAW='b62b9a64e8605b81632a66295cd4e01c99784ae46ea428c59d18deabca042c89'
PLAN='19a0cbeb978ff880167decb0cda473e9951a4f3c630d3412e986438199e1cef0'
DOCS=Path(__file__).resolve().parents[1]/'docs/studio/v7'
PAST={'personal','last','recent','count'}
CONTEXT={'social','volume'}


def role(person):
    return int(sha256(f'pf-vote-1/{person}'.encode()).hexdigest(),16)%3


def parse(lines, index=None):
    """Read only voter ID, candidate, time and vote code. E starts a fresh block."""
    candidate=None
    group=-1
    for raw in lines:
        fields=raw.rstrip(b'\r\n').split(b'\t')
        if fields[0]==b'E':
            candidate=None
            group+=1
        elif fields[0]==b'U':
            candidate=int(fields[1])
            nominee=fields[2]
        elif fields[0]==b'V':
            require(candidate is not None and group>=0)
            uid=int(fields[2])
            ts=datetime.fromisoformat(fields[3].decode('ascii'))
            if min(uid,candidate)<0 or uid==candidate or not 2004<=ts.year<=2007:
                continue
            value=int(fields[1])
            require(value in (-1,0,1))
            if index is not None and ts.year==2007:
                index[group,uid,ts]=(match_key(fields[4],nominee,ts),value)
            yield uid,group,ts,candidate,int(value==1)


def extract(rows, targets=None):
    """Sweep in time order, then find eligible targets separately within each timeline."""
    people=defaultdict(list)
    first={}
    started={}
    times=Counter()
    for u,g,t,c,y in sorted(rows,key=lambda r:r[2]):
        people[u].append((g,t,c,y))
        first.setdefault((g,u),[]).append((t,y))
        started.setdefault(g,t.year)
        times[u,t]+=1
    panel=defaultdict(list)
    for (g,u),visits in first.items():
        if role(u)==0 and (len(visits)==1 or visits[0][0]<visits[1][0]):
            panel[g].append(visits[0])
    output={1:[],2:[]}
    for u,events in sorted(people.items()):
        bucket=role(u)
        if bucket==0:
            continue
        year=2005+bucket
        last={t.date():(t,y) for _,t,_,y in events if t.year<year}
        history=[y for t,y in last.values() if times[u,t]==1][-6:]
        if len(history)<2:
            continue
        for g,t,c,y in events:
            if t.year!=year or started[g]!=year or times[u,t]!=1 or first[g,u][0][0]!=t:
                continue
            before=[vote for stamp,vote in panel[g] if stamp<t]
            if len(before)>=3:
                x=dict(personal=fmean(history),last=history[-1],recent=fmean(history[-2:]),count=len(history),
                       social=fmean(before),volume=log1p(len(before)))
                if targets is not None and bucket==2:
                    targets.append((g,u,t))
                output[bucket].append((x,y,c))
                break
    return output[1],output[2]


def forecasts(weights,train,test):
    features=dict(learned=PAST|CONTEXT,context=CONTEXT,history=PAST)
    require(set(weights)==set(features)|{'base'})
    compare(fmean(y for _,y in train),weights['base'])
    for name,fields in features.items():
        check_fit(weights[name],fields,train)
    result=[]
    for x,_,_ in test:
        p={name:probability(weights[name],x) for name in features}
        p.update(base=weights['base'],personal=x['personal'],last=x['last'])
        result.append(dict(key=token(x),p=p))
    return result


def verify_metrics(preds,test,result):
    by_method={k:[r['p'][k] for r in preds] for k in preds[0]['p']}
    s,m=summarize(by_method,[y for _,y,_ in test],{'candidate':[c for _,_,c in test]})
    primary=s['comparisons']['history']['candidate']
    s.update(primary='history',confusion=m,advantage=max(primary['interval']+primary['leave_one_out'])<0)
    compare(s,{k:result[k] for k in s})
    return primary


SECOND='88d53196fb2564a2e20286dbba818832f718cc352bb181a2101d23d2556f0862'
MONTHS='January February March April May June July August September October November December'.split()


def match_key(voter,nominee,t):
    return token([name.strip().replace(b'_',b' ').hex() for name in (voter,nominee)]+[str(t)[:16].replace(' ','T')])


def secondary(lines,targets):
    matches={k:[] for k,_ in targets}
    row={}
    for line in lines:
        tag,_,value=line.partition(b':')
        if tag==b'SRC':
            row={}
        if tag in (b'SRC',b'TGT',b'VOT'):
            row[tag]=value.strip()
        elif tag==b'DAT' and value.strip().endswith(b'2007'):
            try:
                clock,day,month,year=value.decode('ascii').split()
                h,m=clock.removesuffix(',').split(':')
                t=datetime(int(year),MONTHS.index(month)+1,int(day),int(h),int(m))
            except (ValueError,UnicodeError):
                continue
            k=match_key(row[b'SRC'],row[b'TGT'],t)
            if k in matches:
                matches[k].append(int(row[b'VOT']))
    stats=dict(match=0,disagree=0,missing=0,ambiguous=0)
    for k,y in targets:
        votes=matches[k]
        verdict='missing' if not votes else 'ambiguous' if len(votes)>1 else 'match' if votes[0]==y else 'disagree'
        stats[verdict]+=1
    return stats


RECEIPT='edeb909cf7b5cafa8da6fed5762d8687688b440c8a09fd7be51595296ca91999'
FORECAST='6cc5332aec97041fcc32b668998ca57f4b0a38ebfa3ec29dd5ab3d96670933d7'
SCORE='8f110e920512436541f85082c0ff17fddccaec7e1f1a67795c1adce9345b422f'
AFTER='029e9a29c4ef350f0ab719955da4ade02904b62cef1253af9f7ffc8c6d1e1feb'


def normalized(rows):
    for line in rows:
        if line.startswith((b'SRC:',b'TGT:')):
            yield line[:4]+line[4:].lower()
        elif line.startswith((b'U\t',b'V\t')):
            yield line[:2]+line[2:].lower()
        else:
            yield line


def check_file(path,expected):
    require(sha256(path.read_bytes()).hexdigest()==expected)


def replay(root):
    receipt=load(root/'receipt',RECEIPT)
    sealed=load(root/'predictions',FORECAST)
    report=load(root/'score.json',SCORE)
    require(report['forecast']==FORECAST and report['receipt']==sealed['receipt']==RECEIPT)
    require(report['version']==receipt['version'] and sealed['weights']==report['weights'])
    check_file(DOCS/'ballots-plan.md',PLAN)
    check_file(DOCS/'ballots-check.md',AFTER)
    for key,script in [('fit','helping'),('score','learning_score'),('script','ballots')]:
        check_file(Path(__file__).with_name('studio_'+script+'.py'),receipt['version'][key])
    check_file(root/'votes.gz',RAW)
    check_file(root/'check.gz',SECOND)
    index={}
    targets=[]
    with gunzip(root/'votes.gz') as rows:
        dev,test=extract(parse(rows,index),targets)
    train=[[x,y] for x,y,_ in dev]
    compare(train,load(root/'training',receipt['training']))
    compare([x for x,_,_ in test],load(root/'inputs',receipt['inputs']))
    labels=[dict(key=token(x),y=y,candidate=c,match=index[k][0],raw=index[k][1])
            for (x,y,c),k in zip(test,targets,strict=True)]
    compare(labels,load(root/'outcomes',receipt['outcomes']))
    require(len(train)==217 and len(test)==346 and len({k[1] for k in targets})==len(test))
    preds=forecasts(sealed['weights'],train,test)
    compare(preds,sealed['predictions'])
    primary=verify_metrics(preds,test,report)
    with gunzip(root/'check.gz') as lines:
        require(secondary(lines,[index[k] for k in targets])==report['crosscheck'])
    lower={}
    with gunzip(root/'votes.gz') as lines:
        frequencies=Counter()
        for u,g,t,c,y in parse(normalized(lines),lower):
            if t.year==2007:
                frequencies[lower[g,u,t][0]]+=1
    with gunzip(root/'check.gz') as lines:
        outcome=secondary(normalized(lines),[lower[k] for k in targets if frequencies[lower[k][0]]==1])
    outcome['ambiguous']+=len(test)-sum(outcome.values())
    return dict(forecast=FORECAST,score=SCORE,primary=primary,check_plan=AFTER,normalized=outcome)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,nargs='?',default=Path('runs/studio/ballots'))
    print(json.dumps(replay(parser.parse_args().root),sort_keys=True))
