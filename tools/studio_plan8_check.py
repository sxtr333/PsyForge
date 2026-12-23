"""Re-code only the observed final reply. This does not re-simulate later consequences."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from psyforge.studio import studies, plan_check
from tools.studio_empathy_report import OLD,NEW


def review(root,name):
    totals=Counter()
    changed=[]
    with closing(studies.open_study(root,name)) as db:
        manifest=studies.manifest(db)
        studies.integrity(db)
        for part,seed,_ in manifest['indices']:
            if part=='neutral':
                continue
            run=json.loads(studies.recording(db,part,seed))
            for i,b in enumerate(run['branches']):
                for j,e in enumerate(b['episodes']):
                    if not e['frames']:
                        continue
                    s=e['session']
                    totals['meetings']+=1
                    if s['outcome'].startswith('Остановка') or s['outcome']=='Сомнение':
                        totals['stopped_or_doubt']+=1
                        continue
                    line=e['frames'][-1]['line']
                    check=plan_check.assess(s['tech'],line)
                    was=s['outcome']=='План'
                    now=check['reason']=='план'
                    totals['recorded']+=was
                    totals['rescored']+=now
                    if was!=now:
                        changed.append(dict(part=part,seed=seed,branch=i,episode=j+1,method=s['tech'],
                                            recorded=was,assessment=check,line=line))
    if manifest['version']==8 and changed:
        raise ValueError('Не совпадает правило версии 8')
    return dict(study=name,version=manifest['version'],totals=dict(totals),changed=changed)


if __name__=='__main__':
    results=[review(Path('runs/studio/series'),name) for name in (*OLD,NEW)]
    with Path('docs/studio/v7/plan8-review.json').open('x') as out:
        json.dump(results,out,ensure_ascii=False,indent=2)
