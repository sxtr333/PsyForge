"""Independent BC3 replay. Accept pinned XML on stdin only and emit only totals."""
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from math import isclose
from pathlib import Path
from xml.etree.ElementTree import fromstring
import json
import sys


DOCS = Path(__file__).resolve().parents[1]/'docs/studio/v7'
PLAN = 'd58e5a3fbb1f1c0e15258ea093ffb58915c5e595719a73eaa472b3804eb2c801'
PINS = ['b86fb8e2b572f2fd7d9ffd73c807c4d36683547ba12049529983cc873c11b77c',
        'b16adaecd2b1ecbd27cfd1f5113b3ca695242e96404ddda82234a23f75e4a9ce']
ACTIONS = ('req','prop','cmt')


def require(ok):
    if not ok:
        raise ValueError('BC3 verification failed')


def compare(actual, expected):
    if isinstance(expected, dict):
        require(isinstance(actual, dict) and set(actual) == set(expected))
        for k, value in expected.items():
            compare(actual[k], value)
    elif isinstance(expected, float):
        require(type(actual) is float and isclose(actual,expected,abs_tol=1e-12,rel_tol=0))
    else:
        require(type(actual) is type(expected) and actual == expected)


def extract(corpus, annotations):
    threads = corpus.findall('thread')
    ratings = annotations.findall('thread')
    ids = [x.findtext('listno') for x in threads]
    require(len(ids)==len(set(ids))==len(ratings)==40 and all(ids))
    require(set(ids)=={x.findtext('listno') for x in ratings})
    rows, matched = [], 0
    for k, thread in enumerate(threads):
        ann, = [x for x in ratings if x.findtext('listno')==ids[k]]
        matched += bool(thread.findtext('name') and thread.findtext('name')==ann.findtext('name'))
        groups = ann.findall('annotation')
        require(len(groups)==3 and len({x.findtext('desc') for x in groups if x.findtext('desc')})==3)
        all_ids = [s.get('id') for s in thread.iter('Sent')]
        require(len(set(all_ids))==len(all_ids) and all(all_ids))
        tags=[]
        for g in groups:
            block, = g.findall('labels')
            require(all(t.get('id') in all_ids for t in block))
            tags.append({key:{x.get('id') for x in block.findall(key)} for key in ACTIONS})
        for doc in thread.findall('DOC'):
            stamp = datetime.strptime(doc.findtext('Received'),'%a %b %d %H:%M:%S %z %Y')
            sender = doc.findtext('From')
            members = {s.get('id') for s in doc.iter('Sent')}
            require(sender and sender.strip() and members)
            votes = {a:[bool(members & t[a]) for t in tags] for a in ACTIONS}
            rows.append((stamp,sender,k,votes))
    require(len(rows)==261)
    return rows,matched


def agreement(rows, action):
    votes=[x[3][action] for x in rows]
    pairs=[pair for v in votes for pair in combinations(v,2)]
    counts=Counter(map(sum,votes))
    return dict(counts=[counts[i] for i in range(4)],
                unanimous=sum(len(set(v))==1 for v in votes)/len(votes),
                positive=2*sum(a and b for a,b in pairs)/sum(a+b for a,b in pairs))


def cases(rows, local):
    times,people,threads,_=zip(*rows)
    dates = [(t if local else t.astimezone(timezone.utc)).date() for t in times]
    selected=[]
    n_days=n_threads=0
    for person in set(people):
        own = [i for i,p in enumerate(people) if p==person]
        days = sorted({dates[i] for i in own})
        n_days += len(days)>=3
        n_threads += len({threads[i] for i in own})>=3
        if len(days)<3:
            continue
        unique=Counter(times[i] for i in own)
        last=[max((i for i in own if dates[i]==d),key=times.__getitem__) for d in days]
        for j in sorted(own,key=lambda i:(dates[i],times[i])):
            if unique[times[j]]!=1:
                continue
            hist=[i for i in last if dates[i]<dates[j] and unique[times[i]]==1][-6:]
            if len(hist)<2 or max(times[i] for i in hist)>=times[j]:
                continue
            previous=[i for i,t in enumerate(times) if t<times[j] and people[i]!=person]
            if threads[j] not in {threads[i] for i in previous}:
                continue
            pool=[i for i in previous if threads[i]!=threads[j] and dates[i]<dates[j]]
            if len(pool)>=10:
                selected.append((j,hist,pool))
                break
    total=dict(senders=len(set(people)),three_days=n_days,three_threads=n_threads,
               eligible=len(selected),target_threads=len({threads[j] for j,_,_ in selected}))
    return selected,total


def paired(rows, selected, n_threads, action, threshold):
    values=[int(sum(x[3][action])>=threshold) for x in rows]
    if len(selected)<10 or n_threads<2 or len({values[j] for j,_,_ in selected})<2:
        return None
    base=own=Fraction()
    for j,hist,others in selected:
        b=Fraction(1+sum(values[i] for i in others),len(others)+2)
        p=(4*b+sum(values[i] for i in hist))/(4+len(hist))
        own+=(p-values[j])**2
        base+=(b-values[j])**2
    n=len(selected)
    return dict(personal=float(own/n),base=float(base/n),delta=float((own-base)/n))


def audit(raw):
    require([sha256(x).hexdigest() for x in raw]==PINS)
    require(sha256((DOCS/'bc3-plan.md').read_bytes()).hexdigest()==PLAN)
    summary=json.loads((DOCS/'bc3.json').read_bytes())
    require(summary['plan']==PLAN and summary['source']==PINS)
    require(summary['code']==sha256(Path(__file__).with_name('studio_bc3.py').read_bytes()).hexdigest())
    rows,matched=extract(*map(fromstring,raw))
    compare(summary['quality'],dict(threads=40,excluded=0,unknown=0,ambiguous=0,documents=261,included=261))
    compare(summary['ratings'],{a:agreement(rows,a) for a in ACTIONS})
    result={}
    for mode in ('utc','local'):
        targets,total=cases(rows,mode=='local')
        scores={a:{str(t):paired(rows,targets,total['target_threads'],a,t)
                   for t in (1,2,3)} for a in ACTIONS}
        compare(summary['chronology'][mode],dict(total,scores=scores))
        result[mode]=dict(eligible=total['eligible'],target_threads=total['target_threads'],
                          majority={a:scores[a]['2'] for a in ACTIONS})
    require(result['utc']['eligible']==16)
    return dict(numeric_match=True,threads=40,matching_titles=matched,
                title_review_required=matched!=40,chronology=result)


if __name__=='__main__':
    try:
        output=audit(sys.stdin.buffer.read(8_000_001).split(b'\0'))
    except Exception:
        raise SystemExit('BC3 verification failed') from None
    print(json.dumps(output,indent=2,allow_nan=False))
