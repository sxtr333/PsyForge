"""Audit all direct and combination training courses from completed checkpoints."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tools.studio_preview import preview
from psyforge.studio import course_audit, course, studies


def audit(job):
    task=json.loads(job.read_bytes())
    p=task['params']
    if not task.get('commitment') or p['repeats']>task['done']:
        raise ValueError('Training is not complete')
    records=[]
    for i in range(p['repeats']):
        r=preview(job,i)
        for b,branch in enumerate(r['branches']):
            events=branch['episodes']
            for day,e,n in course_audit.check_course(events):
                s=e['session']
                field=s.get('field')
                after=[a['action'] for a in events[day+1:] if a['phase']=='после']
                if len(after)!=p['followup']:
                    raise ValueError('Follow-up is missing')
                records.append(dict(seed=r['seed'],branch=b,episode=day+1,technique=s['tech'],
                    path=s['course']['path'],trial=s['course']['trial'],stages=n,
                    ending=course_audit.ending(e),outcome=s['outcome'],cast=s.get('cast'),
                    layout=s.get('layout'),movements=len(field['actions']) if field else 0,
                    blocked=field['blocked'] if field else 0,actual=e['action'],
                    control=r['branches'][7]['episodes'][day]['action'],followup=after))
    summary={}
    for i,name in enumerate(course.METHODS[:7]):
        own=[v for v in records if v['branch']==i]
        if len(own)!=2*p['repeats'] or (i<6 and any(v['technique']!=i for v in own)):
            raise ValueError('Expected two visits per course in this protocol')
        summary[name]=dict(meetings=len(own),placed=sum(bool(v['cast']) for v in own),
            positions=dict(Counter(v['layout'] for v in own if v['layout'])),
            movements=sum(v['movements'] for v in own),blocked=sum(v['blocked'] for v in own),
            paths=dict(Counter(v['path'] for v in own)),endings=dict(Counter(v['ending'] for v in own)),
            changed=sum(v['actual']!=v['control'] for v in own))
    return dict(job=job.stem,model=task['model'],weights=task['digest'],partition='training',
                commitment=task['commitment'],courses=summary,rows=records)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('job',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    report=audit(args.job)
    with args.output.open('x') as out:
        json.dump(report,out,ensure_ascii=False,indent=2)
    for k,v in report['courses'].items():
        print(k,v['meetings'],v['placed'],v['movements'],v['blocked'],v['endings'])
