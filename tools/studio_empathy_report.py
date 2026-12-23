"""Recheck fixed experiments and publish only aggregate results for the browser."""
import argparse
from contextlib import closing
from pathlib import Path
import json
from itertools import permutations
import random

from psyforge.studio import studies, replay
from tools import studio_empathy as study

OLD=('7248c29947b44d1386179b0bfdf42657','d6a40ae570f64c9a9c151e44a01b90e8')
NEW='87b888312b804fe5a5d99e178610af4d'


def validate_blind(record):
    identity=record['identity']
    if (identity['protocol']!=study.PLAN or identity['model']!=study.MODEL or
        identity['code']!=study.sha(Path(study.__file__).read_bytes())):
        raise ValueError('Ожидался другой протокол')
    rng=random.Random(record['allocation']['seed'])
    original=[]
    for row,(seed,scene,name,actions) in zip(record['rows'],study.scenarios(),strict=True):
        assignment=rng.choice(list(permutations(range(3))))
        target=assignment[list(scene).index(scene[name]['look'])]
        if (row['seed']!=seed or row['target']!=target or row['leak'] not in range(4) or
            row['guess'] not in range(4) or set(row['conditions'])!=set(study.VIEWS)):
            raise ValueError('Изменена схема эксперимента')
        for arm,channels in study.VIEWS.items():
            reading,_=study.prompt(scene,name,actions,channels)
            condition=row['conditions'][arm]
            if condition['tension']!=reading['state']['tension'] or condition['move'] not in study.course.MOVES:
                raise ValueError('Изменён вход наблюдателя')
        original.append({k:row[k] for k in ('seed','guess','conditions')})
    key=study.sha(study.encode(dict(identity=identity,rows=original)))
    if key!=record['allocation']['key'] or study.comparisons(record['rows'])!=record['summary']:
        raise ValueError('Не совпадает слепая фиксация или сводка')
    return key


BLIND='ba56b4773133f915d08f7117674443948706a7e9f3ba946f3fa79d8af2678e82'
FORCED='95a75848888fae20f637da0676280902de8b2b80e253a453840f5612d643f2bb'
POSITIONS='a6313243c4283347ea3d37dbdb49c25668c7b937965fb69a1000929fc28475f4'


def controls(series,docs,identity):
    from tools import studio_positions, studio_forced
    def read(name):
        return json.loads((docs/(name+'.json')).read_bytes())
    forced=read('forced-blind')
    positions=read('positions-blind')
    if (forced['identity']!=identity or positions['identity']!=identity or
            study.sha((docs/'positions-protocol.md').read_bytes())!=studio_positions.PLAN):
        raise ValueError('Не совпадает среда или план дополнительных проверок')
    trial=read('forced-score')
    if trial!=studio_forced.evaluate(forced,FORCED,trial['seed']):
        raise ValueError('Не совпадает контроль обязательного выбора')
    result=studio_positions.score(positions,POSITIONS,series)
    if read('positions-score')!=result:
        raise ValueError('Не совпадает проверка размещений')
    return trial['summary'],[result['series'][k]['summary'] for k in (*OLD,NEW)]


def report(series,docs):
    blind=json.loads((docs/'empathy-roles.json').read_bytes())
    key=validate_blind(blind)
    if key!=BLIND:
        raise ValueError('Ожидалась зафиксированная слепая проба')
    forced,positions=controls(series,docs,blind['identity'])
    old=study.archive([series/(k+'.sqlite') for k in OLD])
    if study.encode(old)!=(docs/'empathy-archive.json').read_bytes():
        raise ValueError('Не совпадает проверка старых сцен')
    latest=study.archive([series/(NEW+'.sqlite')])
    study.save(docs/'empathy-new.json',latest)
    checks={}
    example=None
    for name in (*OLD,NEW):
        with closing(studies.open_study(series,name)) as db:
            manifest=studies.manifest(db)
            checks[name]=dict(**studies.integrity(db),**replay.reproduce(db))
            if name==NEW:
                if manifest['version']!=8 or manifest['model_digest']!=blind['identity']['digest'] or manifest['sources']!=blind['identity']['engine']:
                    raise ValueError('Версия контрольной серии не совпадает с экспериментом')
                for part,seed,_ in manifest['indices']:
                    if part=='neutral':
                        continue
                    run=json.loads(studies.recording(db,part,seed))
                    for day,event in enumerate(run['branches'][0]['episodes']):
                        for index,frame in enumerate(event['frames']):
                            if frame.get('empathy') and not example:
                                example=dict(id=name,part=part,seed=seed,episode=day+1,frame=index+1)
    if any(v['generated'] or not v['reproduced'] for v in checks.values()):
        raise ValueError('Серия не воспроизводится')
    return dict(model=study.MODEL,key=key,protocol=study.PLAN,checks=checks,example=example,
                forced=forced,positions=positions,
                archived=old['summary'],current=latest['summary'],experiments=blind['summary'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--series',type=Path,default=Path('runs/studio/series'))
    parser.add_argument('--docs',type=Path,default=Path('docs/studio/v7'))
    args=parser.parse_args()
    result=report(args.series,args.docs)
    original=args.docs/'empathy-summary.json'
    if original.exists() and study.sha(original.read_bytes())=='5917f01d3beca5aa3c0ef7cddca8e5f67e86074249ee12a327145eb0af05eb18':
        historical=json.loads(original.read_bytes())
        if not result['checks'][NEW]['same_code']:
            # Compare every original measurement. The installed source revision is time dependent.
            historical['checks'][NEW]['same_code']=False
            if study.encode(historical)!=study.encode(result):
                raise ValueError('Изменились результаты архивной проверки')
            original=args.docs/'empathy-recheck.json'
    print(study.save(original,result),result['example'])
