"""Count eligible trajectories from public Wikimedia metadata without reading human labels."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import md5, sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

DOCS = Path(__file__).resolve().parents[1]/'docs/studio/v7'
PLAN = 'bb576f6ed9d1653231fc7d58241431e6d60736a2e2acf52efdd245498bdc8841'
INDEX = '35348ef473842424f78bee54e83125064eddfbc250ebe49b4258a462a2509126'
ARCHIVES = {
    ('article',2001):(6979919,'a1fbed8660fdb8a25febffe19c39f570'),
    ('article',2002):(6979922,'11f8df4177b0d9f315c308aeb439a4d3'),
    ('article',2003):(6979925,'31a95b6166ab18fe8bcd942f7e74d5eb'),
    ('article',2004):(7038050,'9607a23a8b74c9640f22f4379421ee66'),
    ('user',2001):(6982052,'749c33d93d724607490b059e4674c30d'),
    ('user',2002):(6982055,'2dc7a86a5677948081a18ac5f8c99000'),
    ('user',2003):(6982058,'f4e72d1624c5fd9104e4b68c70e1981e'),
    ('user',2004):(6982061,'96010e67a3a357a949d191b86aafdc57'),
}


def check(test):
    if not test:
        raise ValueError('Unexpected public schema or source')


def select(rows):
    header=next(rows).rstrip().split(b'\t')
    check(header==b'rev_id comment year logged_in ns sample split'.split())
    counts=Counter()
    chosen={}
    seen=set()
    for line in rows:
        key,_,yr,login,ns,sample,_=line.rstrip(b'\r\n').split(b'\t')
        check(key.isdigit() and key not in seen)
        seen.add(key)
        check(sample in (b'random',b'blocked') and login in (b'False',b'True'))
        counts['all']+=1
        if sample!=b'random':
            continue
        counts['random']+=1
        if login!=b'True':
            continue
        place=(ns.decode('ascii'),int(yr))
        if place in ARCHIVES:
            chosen[key]=place
    return chosen,dict(counts,selected=len(chosen))


def utc(raw):
    s=raw.decode('ascii')
    if s.isdigit() and len(s)==14:
        return datetime.strptime(s,'%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
    if s.isdigit() and len(s) in (9,10):
        return datetime.fromtimestamp(int(s),timezone.utc)
    d=datetime.fromisoformat(s)
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)


def flag(value):
    check(value in (b'True',b'False',b'1',b'0'))
    return value in (b'True',b'1')


def collect(rows,place,selected,matches):
    header=next(rows).rstrip().split(b'\t')
    columns=b'rev_id timestamp user_id bot admin'.split()
    if not set(columns)<=set(header):
        raise ValueError('Missing columns: '+str(set(columns)-set(header)))
    indexes=[header.index(c) for c in columns]
    for line in rows:
        parts=line.rstrip(b'\r\n').split(b'\t')
        key=parts[indexes[0]]
        if key not in selected:
            continue
        check(len(parts)==len(header) and key not in matches)
        _,ts,uid,bot,admin=[parts[i] for i in indexes]
        # The distributed TSV writes integral keys as decimal strings.
        uid=uid.removesuffix(b'.0')
        check(not uid or uid.isdigit())
        if selected[key]!=place or utc(ts).year!=place[1]:
            matches[key]='mismatch'
        elif not uid.isdigit() or int(uid)==0:
            matches[key]='anonymous'
        elif flag(bot):
            matches[key]='bot'
        elif flag(admin):
            matches[key]='admin'
        else:
            matches[key]=(int(uid),utc(ts))


def aggregate(selected,matches):
    check(matches.keys()<=selected.keys())
    days=defaultdict(dict)
    counts=Counter(missing=len(selected)-len(matches))
    for key,v in matches.items():
        if isinstance(v,str):
            counts[v]+=1
            continue
        counts['usable']+=1
        user,stamp=v
        lookup=days[user]
        value=(stamp,int(key))
        lookup[stamp.date()]=min(value,lookup.get(stamp.date(),value))
    lengths=Counter(min(3,len(d)) for d in days.values())
    first_three=[sorted(v.values())[:3] for v in days.values() if len(v)>=3]
    return dict(rows=dict(counts),accounts=len(days),one_day=lengths[1],two_days=lengths[2],
                at_least_three=len(first_three),enough_for_annotation_check=len(first_three)>=200)


def stream(place,selected,matches):
    fid,expected=ARCHIVES[place]
    archive=subprocess.check_output(['curl','--fail','--silent','--show-error','--location',
        '--max-time','180','--max-filesize','100000000','https://ndownloader.figshare.com/files/'+str(fid)])
    check(md5(archive,usedforsecurity=False).hexdigest()==expected)
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as f:
        for member in f:
            if member.isfile() and member.size:
                with f.extractfile(member) as source:
                    collect(source,place,selected,matches)
    return sha256(archive).hexdigest()


def run(path):
    check(sha256((DOCS/'discussions-plan.md').read_bytes()).hexdigest()==PLAN)
    check(sha256(path.read_bytes()).hexdigest()==INDEX)
    with path.open('rb') as src:
        selected,counts=select(src)
    matches={}
    archives={}
    for place in ARCHIVES:
        if place in selected.values():
            print(*place,flush=True)
            archives[str(ARCHIVES[place][0])]=stream(place,selected,matches)
    return dict(index=INDEX,archives=archives,plan=PLAN,selection=counts,summary=aggregate(selected,matches))


if __name__=='__main__':
    data=run(Path(sys.argv[1]))
    print(json.dumps(data))
