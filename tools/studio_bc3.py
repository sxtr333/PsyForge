"""Aggregate-only BC3 chronology and independent-label feasibility check."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from statistics import fmean
import sys
from xml.etree import ElementTree as ET

PLAN = 'd58e5a3fbb1f1c0e15258ea093ffb58915c5e595719a73eaa472b3804eb2c801'
PINS = ('b86fb8e2b572f2fd7d9ffd73c807c4d36683547ba12049529983cc873c11b77c',
        'b16adaecd2b1ecbd27cfd1f5113b3ca695242e96404ddda82234a23f75e4a9ce')
CODES = ('req','prop','cmt')
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def check(valid):
    if not valid:
        raise ValueError('BC3 data or study definition mismatch')


def timestamp(raw):
    _, month, day, clock, zone, year = raw.split()
    dt = datetime.strptime(year+' '+day+' '+clock+' '+zone,'%Y %d %H:%M:%S %z')
    return dt.replace(month=MONTHS.index(month)+1)


@dataclass(frozen=True,repr=False)
class Message:
    person: str
    thread: str
    time: datetime
    votes: tuple


def index(xml):
    items = xml.findall('thread')
    table = {t.findtext('listno'):t for t in items}
    check(len(table)==len(items) and all(table))
    return table


def parse(corpus,annotations):
    source, labels = index(corpus),index(annotations)
    check(set(source)==set(labels))
    records = []
    stats = dict(threads=len(source),excluded=0,unknown=0,ambiguous=0,documents=0)
    for key, thread in source.items():
        docs = thread.findall('DOC')
        stats['documents'] += len(docs)
        mapped = {}
        ids = [s.get('id') for s in thread.findall('DOC/Text/Sent')]
        for i,d in enumerate(docs):
            for s in d.findall('Text/Sent'):
                mapped[s.get('id')] = i
        raters = labels[key].findall('annotation')
        names = {r.findtext('desc') for r in raters}
        check(len(raters)==len(names)==3 and all(names))
        marked = [set() for _ in docs]
        missing = 0
        for j,rater in enumerate(raters):
            block, = rater.findall('labels')
            for tag in block:
                sid = tag.get('id')
                if not sid or sid not in mapped:
                    missing += 1
                elif tag.tag in CODES:
                    marked[mapped[sid]].add((j,tag.tag))
        ambiguous = (len(ids)!=len(mapped) or not all(ids) or len(set(mapped.values()))!=len(docs))
        stats['unknown'] += missing
        stats['ambiguous'] += int(ambiguous)
        if missing or ambiguous:
            stats['excluded']+=1
            continue
        for doc,choices in zip(docs,marked,strict=True):
            who=doc.findtext('From')
            check(who and who.strip())
            counts=tuple(sum((j,c) in choices for j in range(3)) for c in CODES)
            records.append(Message(who,key,timestamp(doc.findtext('Received')),counts))
    stats['included']=len(records)
    return records,stats


def concordance(values):
    hist = Counter(values)
    n=sum(hist.values())
    check(n>0 and set(hist)<=set(range(4)))
    both=3*hist[3]+hist[2]
    yes=3*hist[3]+2*hist[2]+hist[1]
    return dict(counts=[hist[i] for i in range(4)],unanimous=(hist[0]+hist[3])/n,
                positive=both/yes if yes else None)


def select(records,local=False):
    def day(m):
        return m.time.date() if local else m.time.astimezone(timezone.utc).date()
    people=defaultdict(list)
    discussions=defaultdict(list)
    for m in records:
        people[m.person].append(m)
        discussions[m.thread].append(m)
    stats = dict(senders=len(people),
                 three_days=sum(len({day(m) for m in msgs})>=3 for msgs in people.values()),
                 three_threads=sum(len({m.thread for m in msgs})>=3 for msgs in people.values()))
    selected=[]
    for author,msgs in people.items():
        by_day=defaultdict(list)
        for m in msgs:
            by_day[day(m)].append(m)
        times=Counter(m.time for m in msgs)
        history=[]
        for d,batch in sorted(by_day.items()):
            batch.sort(key=lambda m:m.time)
            for target in batch:
                if len(history)<2 or times[target.time]!=1:
                    continue
                if not any(m.person!=author and m.time<target.time for m in discussions[target.thread]):
                    continue
                others=[m for m in records if m.person!=author and m.thread!=target.thread
                        and m.time<target.time and day(m)<d]
                if len(others)<10 or any(m.time>=target.time for m in history[-6:]):
                    continue
                selected.append((history[-6:],others,target))
                break
            else:
                if times[batch[-1].time]==1:
                    history.append(batch[-1])
                continue
            break
    stats.update(eligible=len(selected),target_threads=len({m.thread for _,_,m in selected}))
    return selected,stats


def compare(cases,code,threshold):
    def vote(m):
        return int(m.votes[code]>=threshold)
    truth=[vote(t) for _,_,t in cases]
    if len(cases)<10 or len({t.thread for _,_,t in cases})<2 or len(set(truth))!=2:
        return None
    pairs=[]
    for (past,others,_),y in zip(cases,truth,strict=True):
        base=(1+sum(map(vote,others)))/(2+len(others))
        personal=(sum(map(vote,past))+4*base)/(len(past)+4)
        pairs.append(((personal-y)**2,(base-y)**2))
    return dict(personal=fmean(p[0] for p in pairs),base=fmean(p[1] for p in pairs),
                delta=fmean(a-b for a,b in pairs))


def analyze(records):
    report={}
    for mode in ('utc','local'):
        cases,stats=select(records,mode=='local')
        stats['scores']={c:{str(n):compare(cases,i,n) for n in (1,2,3)} for i,c in enumerate(CODES)}
        report[mode]=stats
    return dict(chronology=report,
                ratings={c:concordance(m.votes[i] for m in records) for i,c in enumerate(CODES)})


def review(raw):
    path=Path(__file__).resolve()
    plan=path.parents[1]/'docs/studio/v7/bc3-plan.md'
    check(sha256(plan.read_bytes()).hexdigest()==PLAN)
    check(tuple(sha256(b).hexdigest() for b in raw)==PINS)
    rows,quality=parse(*(ET.fromstring(b) for b in raw))
    return dict(credit='BC3. Ulrich, Murray & Carenini, UBC. CC BY-SA 3.0. Aggregate calculations by PsyForge.',
                plan=PLAN,source=PINS,code=sha256(path.read_bytes()).hexdigest(),quality=quality,
                **analyze(rows))


if __name__=='__main__':
    # Two XML files separated by NUL. Do not save the source or print input values.
    data=sys.stdin.buffer.read(8_000_001)
    check(len(data)<=8_000_000)
    print(json.dumps(review(data.split(b'\0')),indent=2,allow_nan=False))
