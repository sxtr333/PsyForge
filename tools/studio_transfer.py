"""Out-of-time transfer. Only anonymous summaries go to the frozen forecaster."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timedelta
from math import log1p
from statistics import fmean
from pathlib import Path
from unicodedata import normalize
import gzip
from tools import studio_ballots as original
from tools.studio_ballots import sha,check,encode,save,read,DOCS,models

PLAN='c5817fdf794af66598396b8528c070ff892c81a3b753c54d76893a7fc5db6cb2'
MODEL='8f110e920512436541f85082c0ff17fddccaec7e1f1a67795c1adce9345b422f'


def normalized(raw):
    return ' '.join(normalize('NFKC',raw.decode('utf-8')).casefold().replace('_',' ').split())


def name(raw):
    clean=normalized(raw)
    return sha(('pf-transfer-1/'+clean).encode()) if clean else None


def prior(rows,prefixes):
    seen=set()
    for line in rows:
        parts=line.rstrip(b'\r\n').split(b'\t')
        if parts[0] in (b'V',b'U'):
            try:
                seen.add(name(parts[-1]))
            except UnicodeDecodeError as e:
                prefix=normalized(parts[-1][:e.start])
                check(bool(prefix))
                prefixes.add(prefix)
    return seen


def records(rows,seen,counts,prefixes=()):
    rec={}
    for line in rows:
        tag,_,v=line.partition(b':')
        if tag==b'SRC':
            rec={}
        if tag in (b'SRC',b'TGT',b'VOT',b'YEA'):
            rec[tag]=v.strip()
        if tag!=b'DAT':
            continue
        counts['raw']+=1
        u,c=name(rec[b'SRC']),name(rec[b'TGT'])
        if normalized(rec[b'SRC']).startswith(tuple(prefixes)):
            seen.add(u)
        year=int(rec[b'YEA'])
        if year<2009:
            seen.update((u,c))
        if not (u and c and u!=c and 2009<=year<=2012):
            continue
        try:
            clock,day,month,yr=v.decode('ascii').split()
            hour,minute=map(int,clock.removesuffix(',').split(':'))
            at=datetime(int(yr),original.MONTHS.index(month)+1,int(day),hour,minute)
            if at.year!=year:
                continue
        except ValueError:
            continue
        check(rec[b'VOT'] in (b'1',b'0',b'-1'))
        counts['dated']+=1
        yield u,c,at,int(rec[b'VOT']==b'1')


def build(rows,seen,counts):
    starts={}
    people=defaultdict(list)
    first={}
    same=Counter()
    ties=Counter()
    for u,c,t,y in sorted(rows,key=lambda r:r[2]):
        g=c,t.year
        if t-starts.setdefault(g,t)>=timedelta(days=7):
            continue
        counts['window']+=1
        people[u].append((c,t,y))
        first.setdefault((u,g),(t,y))
        same[u,t]+=1
        ties[u,c,t]+=1
    background=defaultdict(list)
    for (u,g),(t,y) in first.items():
        if int(u,16)%3==0 and ties[u,g[0],t]==1:
            background[g].append((t,y))
    inputs,truth=[],[]
    for u,events in sorted(people.items()):
        if u in seen or int(u,16)%3==0:
            continue
        last={}
        for c,t,y in events:
            last[t.date()]=(t,y)
        for c,t,y in events:
            g=c,t.year
            if t.year<2010 or same[u,t]!=1 or first[u,g][0]!=t:
                continue
            votes=[v for stamp,v in background[g] if stamp<t]
            if len(votes)<3:
                continue
            hist=[v for stamp,v in last.values() if stamp.year<t.year and same[u,stamp]==1][-6:]
            if len(hist)<2:
                continue
            x=dict(personal=fmean(hist),last=hist[-1],recent=fmean(hist[-2:]),count=len(hist),
                   social=fmean(votes),volume=log1p(len(votes)))
            inputs.append(x)
            truth.append(dict(key=sha(encode(x)),candidate=c,year=t.year,y=y))
            break
    counts.update(test=len(inputs),candidates=len({e['candidate'] for e in truth}))
    return inputs,truth


def version():
    check(sha((DOCS/'transfer-plan.md').read_bytes())==PLAN)
    original_report=read(DOCS/'ballots.json',MODEL)
    check(original_report['version']==original.version())
    return dict(plan=PLAN,model=MODEL,script=sha(Path(__file__).read_bytes()),source=original.SECOND,
                exclude=original.SOURCE)


def prepare(root,source):
    protocol=version()
    check(sha((source/'votes.gz').read_bytes())==original.SOURCE)
    check(sha((source/'check.gz').read_bytes())==original.SECOND)
    with gzip.open(source/'votes.gz') as rows:
        prefixes=set()
        seen=prior(rows,prefixes)
    counts=Counter()
    with gzip.open(source/'check.gz') as rows:
        xs,ys=build(records(rows,seen,counts,prefixes),seen,counts)
    print(dict(counts))
    check(counts['raw']==198275 and len(xs)>=10 and counts['candidates']>=2)
    return save(root/'receipt',dict(version=protocol,counts=counts,
                inputs=save(root/'inputs',xs),outcomes=save(root/'outcomes',ys)))


def forecast(root,key):
    rec=read(root/'receipt',key)
    check(rec['version']==version())
    weights=read(DOCS/'ballots.json',MODEL)['weights']
    xs=read(root/'inputs',rec['inputs'])
    return dict(receipt=key,predictions=[dict(key=sha(encode(x)),p=original.predict(weights,x)) for x in xs])


def evaluate(ps,labels):
    ys=[r['y'] for r in labels]
    clusters=[r['candidate'] for r in labels]
    stats=models.scoring.evaluate(ps,ys,dict(candidate=clusters))
    main=stats['comparisons']['history']['candidate']
    yearly={}
    for year in sorted({r['year'] for r in labels}):
        ids=[i for i,r in enumerate(labels) if r['year']==year]
        yearly[str(year)]=dict(n=len(ids),observed=fmean(ys[i] for i in ids),
            brier={k:fmean((ps[i][k]-ys[i])**2 for i in ids) for k in ps[0]})
    stats.update(primary='history',advantage=max(main['interval']+main['leave_one_out'])<0,
                 years=yearly,confusion={k:models.matrix([p[k] for p in ps],ys) for k in ps[0]})
    return stats


def score(root,key,lock):
    rec=read(root/'receipt',key)
    saved=read(root/'predictions',lock)
    check(saved==forecast(root,key))
    labels=read(root/'outcomes',rec['outcomes'])
    ps=[]
    for p,l in zip(saved['predictions'],labels,strict=True):
        check(p['key']==l['key'])
        ps.append(p['p'])
    return dict(**evaluate(ps,labels),version=rec['version'],counts=rec['counts'],receipt=key,
                forecast=lock,credit=read(DOCS/'ballots.json',MODEL)['credit'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--source',type=Path,default=Path('runs/studio/ballots'))
    parser.add_argument('--receipt')
    parser.add_argument('--forecast')
    a=parser.parse_args()
    check(not a.forecast or a.receipt)
    if a.forecast:
        print(save(a.root/'score.json',score(a.root,a.receipt,a.forecast)))
    elif a.receipt:
        print(save(a.root/'predictions',forecast(a.root,a.receipt)))
    else:
        print(prepare(a.root,a.source))
