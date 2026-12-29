"""Independent reconstruction of the out-of-time transfer, from both SNAP archives."""
from datetime import datetime,timedelta
from collections import defaultdict,Counter
from pathlib import Path
from hashlib import sha256
from math import log1p
from statistics import fmean
from unicodedata import normalize
import gzip
import argparse
from tools.studio_learning_verify import load,require,compare,token,summarize
from tools.studio_helping_verify import probability
from tools.studio_ballots_verify import DOCS,RAW,SECOND,SCORE,check_file,MONTHS

LOCK='f69fef8250b21047ccc2c868ca871476636afdb644ec178c3340e3ab0f31440a'
FORECAST='b3db04aa1cb0a68704763be684f7ad2e5ece969896bf8be2ec58d5c4d280485b'
REPORT='9e19c6a7f823aae41165a914d9fa8ecb5e015f3b650bde1c0fa6164a4719379a'


def ident(text):
    return ' '.join(normalize('NFKC',text).casefold().replace('_',' ').split())


def code(text):
    return sha256(('pf-transfer-1/'+text).encode()).hexdigest()


def tables(source):
    users=set()
    prefix=set()
    with gzip.open(source/'votes.gz') as f:
        for raw in f:
            if raw.startswith((b'V\t',b'U\t')):
                name=raw.rstrip(b'\n\r').split(b'\t')[-1]
                try:
                    users.add(ident(name.decode()))
                except UnicodeDecodeError as e:
                    prefix.add(ident(name[:e.start].decode()))
    contests=defaultdict(list)
    count=0
    with gzip.open(source/'check.gz') as f:
        for raw in f:
            if raw.startswith(b'SRC:'):
                item={}
            if raw[:4] not in {b'SRC:',b'TGT:',b'VOT:',b'YEA:',b'DAT:'}:
                continue
            item[raw[:3]]=raw[4:].decode('utf-8').strip()
            if raw[:4]!=b'DAT:':
                continue
            u,c=map(ident,(item[b'SRC'],item[b'TGT']))
            year=int(item[b'YEA'])
            if year<2009:
                users.update((u,c))
            if not (u and c and u!=c and 2009<=year<=2012):
                continue
            try:
                time,d,m,y=item[b'DAT'].split()
                h,minute=time.rstrip(',').split(':')
                t=datetime(int(y),MONTHS.index(m)+1,int(d),int(h),int(minute))
            except ValueError:
                continue
            if t.year==year:
                contests[c,year].append((t,u,int(item[b'VOT']=='1')))
                count+=1
    require(count==49857)
    return contests,users,tuple(prefix)


def reconstruct(contests,users,prefix):
    timelines=defaultdict(list)
    openings={}
    context=defaultdict(list)
    for (c,year),rows in contests.items():
        end=min(t for t,u,v in rows)+timedelta(days=7)
        tally=defaultdict(list)
        for t,u,v in rows:
            if t<end:
                timelines[u].append((t,c,v))
                tally[u].append((t,v))
        for u,ballots in tally.items():
            t,y=min(ballots)
            openings[u,c,year]=t
            if int(code(u),16)%3==0 and sum(r[0]==t for r in ballots)==1:
                context[c,year].append((t,y))
    result=[]
    for u,events in timelines.items():
        if u in users or u.startswith(prefix) or int(code(u),16)%3==0:
            continue
        unique=Counter(t for t,c,y in events)
        for t,c,y in sorted(events):
            if t.year==2009 or t!=openings[u,c,t.year] or unique[t]!=1:
                continue
            prior=defaultdict(list)
            for stamp,_,v in events:
                if stamp.year<t.year:
                    prior[stamp.date()].append((stamp,v))
            hist=[max(prior[day])[1] for day in sorted(prior) if unique[max(prior[day])[0]]==1][-6:]
            other=[z for time,z in context[c,t.year] if time<t]
            if len(other)<3 or len(hist)<2:
                continue
            x=dict(count=len(hist),last=hist[-1],recent=sum(hist[-2:])/2,personal=sum(hist)/len(hist),
                   social=sum(other)/len(other),volume=log1p(len(other)))
            result.append((code(u),x,dict(key=token(x),y=y,candidate=code(c),year=t.year)))
            break
    return sorted(result)


def replay(root,source):
    check_file(source/'votes.gz',RAW)
    check_file(source/'check.gz',SECOND)
    rec=load(root/'receipt',LOCK)
    sealed=load(root/'predictions',FORECAST)
    report=load(root/'score.json',REPORT)
    check_file(DOCS/'transfer-plan.md',rec['version']['plan'])
    check_file(Path(__file__).with_name('studio_transfer.py'),rec['version']['script'])
    require(report['receipt']==sealed['receipt']==LOCK and report['forecast']==FORECAST)
    require(rec['version']==report['version'] and rec['version']['model']==SCORE)
    weights=load(DOCS/'ballots.json',SCORE)['weights']
    cases=reconstruct(*tables(source))
    xs=[x for _,x,_ in cases]
    labels=[l for _,_,l in cases]
    compare(xs,load(root/'inputs',rec['inputs']))
    compare(labels,load(root/'outcomes',rec['outcomes']))
    require(len(set(u for u,_,_ in cases))==len(cases)==301)
    p=defaultdict(list)
    for x,s in zip(xs,sealed['predictions'],strict=True):
        probs={k:probability(weights[k],x) for k in ('learned','history','context')}
        probs.update(last=x['last'],personal=x['personal'],base=weights['base'])
        compare(dict(key=token(x),p=probs),s)
        for k,v in probs.items():
            p[k].append(v)
    y=[l['y'] for l in labels]
    groups=[l['candidate'] for l in labels]
    stats,matrix=summarize(p,y,{'candidate':groups})
    diff=stats['comparisons']['history']['candidate']
    stats.update(primary='history',advantage=max(diff['interval']+diff['leave_one_out'])<0,confusion=matrix)
    compare(stats,{k:report[k] for k in stats})
    for year in (2010,2011,2012):
        ids=[i for i,row in enumerate(labels) if row['year']==year]
        compare(dict(observed=fmean(y[i] for i in ids),n=len(ids),
                     brier={k:fmean((y[i]-v[i])**2 for i in ids) for k,v in p.items()}),report['years'][str(year)])
    print(len(cases),'forecasts checked across',len(set(groups)),'candidates')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,nargs='?',default=Path('runs/studio/ballot-transfer'))
    parser.add_argument('--source',type=Path,default=Path('runs/studio/ballots'))
    a=parser.parse_args()
    replay(a.root,a.source)
