"""Audit a finished Studio 7 cycle and its parent without contacting inference."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
from psyforge.studio import studies, discovery, replay, course_audit


def verify(db, series, job):
    r=studies.manifest(db)
    p=r['params']
    if (r['version'] not in (7,8) or r['model']!='qwen2.5:14b-instruct' or p['order']!='discover'
            or job['state']!='done' or job['result']!=r['id'] or job['digest']!=r['model_digest']
            or job['sources']!=r['sources'] or job['commitment']!=r['discovery']['commitment']
            or datetime.fromisoformat(job['frozen_at'])>datetime.fromisoformat(job['updated'])):
        raise ValueError('Job, engine or hypothesis mismatch')
    prior=p.get('prior')
    if prior:
        with closing(studies.open_study(series, prior['parent'])) as parent:
            studies.integrity(parent)
            if discovery.continuation(studies.manifest(parent))!=prior:
                raise ValueError('Parent result changed')
    expected=[(k,i) for k in studies.PARTS for i in range(p['seed'] if k=='training' else r['first'],
               (p['seed'] if k=='training' else r['first'])+p['repeats'])]
    if [(k,i) for k,i,_ in r['indices']]!=expected or r["first"]!=p["seed"]+p["repeats"]:
        raise ValueError('Seed ranges differ')
    proof=studies.integrity(db)
    proof.update(replay.reproduce(db))
    proof.update(seconds=job['seconds'],frozen_at=job['frozen_at'],missing=0,by_seed=[])
    if proof['replays']!=r["totals"]["agent_lines"] or proof['generated']!=0 or not proof['same_code']:
        raise ValueError('Replay must use exactly the recorded draws')
    for seed in range(r["first"],r["first"]+p["repeats"]):
        def read(part):
            return json.loads(studies.recording(db,part,seed))['branches']
        actual,neutral=read('validation'),read('neutral')
        values=[]
        for i,b in enumerate(actual):
            for e,c,u in zip(b['episodes'],actual[7]['episodes'],neutral[i]['episodes'],strict=True):
                if any(e[k]!=u[k] for k in ('event','date','who','load','phase')):
                    raise ValueError('Different schedules')
                if any(c[k]!=u[k] for k in ('action','answer','line','after','trust')):
                    raise ValueError('No-transfer differs from control')
            es=[e for e in b['episodes'] if e['phase']==p['window']]
            values.append(studies.metrics(es)[p['endpoint']]/len(es))
        proof["by_seed"].append(dict(seed=seed,values=values,
            differences=[values[6]-v for v in values]))
    for comp in [dict(method=7,**r['estimates'][6])]+r['contrasts']:
        i=comp['method']
        diffs=[row['differences'][i] for row in proof['by_seed']]
        if studies.interval(diffs)!={k:v for k,v in comp.items() if k!='method'}:
            raise ValueError('Paired comparison mismatch')
    return r,proof


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('job',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    job=json.loads(args.job.read_bytes())
    root=args.job.parent.parent/'series'
    with closing(studies.open_study(root,job['id'])) as db:
        r,proof=verify(db,root,job)
    proof['database_bytes']=(root/(r['id']+'.sqlite')).stat().st_size
    proof['checkpoint_bytes']=args.job.with_suffix('.sqlite').stat().st_size
    audit=course_audit.audit(root/(r['id']+'.sqlite'))
    cycle=r['discovery']['plan']['cycle']
    args.output.mkdir(parents=True,exist_ok=True)
    for name,obj in [('series',r),('replay',proof),('course-audit',audit)]:
        path=args.output/f'{name}-{cycle}.json'
        data=json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)
        if path.exists() and path.read_text()!=data:
            raise ValueError('Refusing to overwrite a different report')
        path.write_text(data)
    print(r['id'],cycle,r['candidate'],r['estimates'][6],proof['events'])


if __name__=="__main__":
    main()
