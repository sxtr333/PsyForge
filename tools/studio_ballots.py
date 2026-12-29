"""Disjoint historical vote forecasting. Never expose identifiers in the report."""
from collections import Counter, defaultdict
from datetime import datetime
from math import log1p
from pathlib import Path
from statistics import fmean
from typing import NamedTuple
import argparse
import gzip
from tools import studio_helping as models
from tools.studio_cooperation import check, save, sha, encode
from tools.studio_learning_inputs import read, DOCS

PLAN='19a0cbeb978ff880167decb0cda473e9951a4f3c630d3412e986438199e1cef0'
SOURCE='b62b9a64e8605b81632a66295cd4e01c99784ae46ea428c59d18deabca042c89'
SECOND='88d53196fb2564a2e20286dbba818832f718cc352bb181a2101d23d2556f0862'
PAST=('personal','last','recent','count')
SOCIAL=('social','volume')
FEATURES=dict(history=PAST,context=SOCIAL,learned=PAST+SOCIAL)
MONTHS='January February March April May June July August September October November December'.split()


class Vote(NamedTuple):
    user:int
    nominee:int
    election:int
    at:datetime
    decision:int
    match:str


def role(uid):
    return int(sha(('pf-vote-1/'+str(uid)).encode()),16)%3


def match_key(voter,candidate,when):
    def clean(raw):
        return raw.strip().replace(b'_',b' ').hex()
    return sha(encode([clean(voter),clean(candidate),when.isoformat(timespec='minutes')]))


def parse(rows,counts):
    election=0
    nominee=None
    for raw in rows:
        a=raw.rstrip(b'\r\n').split(b'\t')
        if a[0]==b'E':
            election+=1
            nominee=None
        elif a[0]==b'U':
            nominee,name=int(a[1]),a[2]
        elif a[0]==b'V':
            check(len(a)==5 and nominee is not None and election>0)
            counts['raw']+=1
            dt=datetime.fromisoformat(a[3].decode('ascii'))
            user=int(a[2])
            if not 2004<=dt.year<=2007:
                counts['outside']+=1
            elif min(user,nominee)<0 or user==nominee:
                counts['invalid_or_self']+=1
            else:
                check(a[1] in (b'0',b'1',b'-1'))
                yield Vote(user,nominee,election,dt,int(a[1]),match_key(a[4],name,dt))
    counts['elections']=election


def partition(votes,counts):
    users=defaultdict(list)
    discussions=defaultdict(list)
    times=Counter()
    for v in votes:
        users[v.user].append(v)
        discussions[v.election].append(v)
        times[v.user,v.at]+=1
    context={}
    for events in discussions.values():
        first={}
        start=min(v.at for v in events).year
        bg=[]
        for v in sorted(events,key=lambda v:v.at):
            if v.user in first:
                continue
            first[v.user]=v.at
            if role(v.user)==0:
                if sum(w.user==v.user and w.at==v.at for w in events)==1:
                    bg.append(v)
            elif v.at.year==start and times[v.user,v.at]==1:
                prior=[w.decision==1 for w in bg if w.at<v.at]
                if len(prior)>=3:
                    context[v]=(fmean(prior),log1p(len(prior)))
    train,inputs,labels=[],[],[]
    for uid,events in sorted(users.items()):
        group=role(uid)
        if not group:
            continue
        year=2005+group
        days=defaultdict(list)
        possible=[]
        for v in sorted(events,key=lambda v:v.at):
            if v.at.year<year:
                days[v.at.date()].append(v)
            elif v.at.year==year and v in context:
                possible.append(v)
        history=[int(vs[-1].decision==1) for vs in days.values()
                 if times[uid,vs[-1].at]==1][-6:]
        if len(history)<2 or not possible:
            continue
        target=possible[0]
        social,volume=context[target]
        x=dict(personal=fmean(history),last=history[-1],recent=fmean(history[-2:]),
               count=len(history),social=social,volume=volume)
        y=int(target.decision==1)
        if group==1:
            train.append([x,y])
        else:
            inputs.append(x)
            labels.append(dict(key=sha(encode(x)),candidate=target.nominee,y=y,
                               match=target.match,raw=target.decision))
    counts.update(training=len(train),test=len(inputs),candidates=len({i['candidate'] for i in labels}))
    return train,inputs,labels


def version():
    check(sha((DOCS/'ballots-plan.md').read_bytes())==PLAN)
    return dict(plan=PLAN,source=SOURCE,secondary=SECOND,script=sha(Path(__file__).read_bytes()),
                fit=sha(Path(models.__file__).read_bytes()),score=sha(Path(models.scoring.__file__).read_bytes()))


def prepare(root):
    source=root/'votes.gz'
    check(sha(source.read_bytes())==SOURCE)
    counts=Counter()
    with gzip.open(source,'rb') as rows:
        train,inputs,labels=partition(parse(rows,counts),counts)
    print(dict(counts))
    check(counts['raw']==114040 and min(len(train),len(inputs),counts['candidates'])>=10)
    return save(root/'receipt',dict(version=version(),counts=counts,training=save(root/'training',train),
                                   inputs=save(root/'inputs',inputs),outcomes=save(root/'outcomes',labels)))


def predict(weights,x):
    check(set(x)==set(PAST+SOCIAL))
    return dict(**{k:models.predict(weights[k],x) for k in FEATURES},
                last=x['last'],personal=x['personal'],base=weights['base'])


def fit(root,key):
    rec=read(root/'receipt',key)
    check(rec['version']==version())
    train=read(root/'training',rec['training'])
    inputs=read(root/'inputs',rec['inputs'])
    weights={k:models.fit(train,names) for k,names in FEATURES.items()}
    weights['base']=fmean(y for _,y in train)
    return save(root/'predictions',dict(receipt=key,weights=weights,predictions=[
        dict(key=sha(encode(x)),p=predict(weights,x)) for x in inputs]))


def crosscheck(rows,labels):
    matches=defaultdict(list)
    targets={v['match'] for v in labels}
    for line in rows:
        if line.startswith(b'SRC:'):
            item={b'SRC':line[4:].strip()}
        elif line[:4] in (b'TGT:',b'VOT:',b'DAT:'):
            item[line[:3]]=line[4:].strip()
            if line.startswith(b'DAT:'):
                try:
                    hm,d,month,year=item[b'DAT'].decode('ascii').split()
                    if year!='2007':
                        continue
                    hour,minute=map(int,hm.rstrip(',').split(':'))
                    dt=datetime(2007,MONTHS.index(month)+1,int(d),hour,minute)
                except ValueError:
                    continue
                key=match_key(item[b'SRC'],item[b'TGT'],dt)
                if key in targets:
                    matches[key].append(int(item[b'VOT']))
    result=dict(match=0,missing=0,ambiguous=0,disagree=0)
    for v in labels:
        values=matches[v['match']]
        status=('missing' if not values else 'ambiguous' if len(values)>1 else
                'match' if values[0]==v['raw'] else 'disagree')
        result[status]+=1
    return result


def score(root,key,forecast):
    rec=read(root/'receipt',key)
    sealed=read(root/'predictions',forecast)
    check(sealed['receipt']==key and rec['version']==version())
    inputs=read(root/'inputs',rec['inputs'])
    labels=read(root/'outcomes',rec['outcomes'])
    ps,ys,groups=[],[],[]
    for x,p,t in zip(inputs,sealed['predictions'],labels,strict=True):
        check(p['key']==t['key']==sha(encode(x)) and p['p']==predict(sealed['weights'],x))
        ps.append(p['p'])
        ys.append(t['y'])
        groups.append(t['candidate'])
    check(sha((root/'check.gz').read_bytes())==SECOND)
    with gzip.open(root/'check.gz','rb') as rows:
        secondary=crosscheck(rows,labels)
    stats=models.scoring.evaluate(ps,ys,dict(candidate=groups))
    main=stats['comparisons']['history']['candidate']
    stats.update(primary='history',advantage=max(main['interval']+main['leave_one_out'])<0,
                 confusion={k:models.matrix([p[k] for p in ps],ys) for k in ps[0]})
    return save(root/'score.json',dict(**stats,receipt=key,forecast=forecast,counts=rec['counts'],
                weights=sealed['weights'],version=version(),crosscheck=secondary,
                credit='Leskovec, Huttenlocher & Kleinberg (2010) https://snap.stanford.edu/data/wiki-Elec.html and West et al. (2014) https://snap.stanford.edu/data/wiki-RfA.html. Aggregate reanalysis.'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--receipt')
    parser.add_argument('--forecast')
    args=parser.parse_args()
    check(not args.forecast or args.receipt)
    print(score(args.root,args.receipt,args.forecast) if args.forecast else
          fit(args.root,args.receipt) if args.receipt else prepare(args.root))
