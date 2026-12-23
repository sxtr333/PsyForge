"""Evaluate two text rules and audit a real local Studio recording."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import argparse

from psyforge.studio import course, studies, course_audit
from tools.studio_curves import DOCS, reproduce, slim, verify
from tools.studio_empathy import save

ENGINE='478cde558647edfd0871bea10e0b29fdd5d49f1e18469190925fd2583c897a2b'
V2='8c04f658370c85e5a55f07fdadec2871355f79959928fd0e1b4c3b2dd028112e'
CHECKS={'final':'d296763e0dd9a02f9614edf3305bd1571b359f212a780027e051ad1f006ab4b5',
        'probe':'8be4881ac73892b1048b57b02fa0e04977e5c6e70972f94084a0ab415e320cd1',
        'holdout':'6a8a743ed4c474e75f99a6461a4757efe8f599598da5dfd007cdf54d41cf61f7'}


def evaluate():
    if sha256(Path(course.__file__).read_bytes()).hexdigest()!=ENGINE:
        raise ValueError('Другая редакция распознавания')
    result={'engine':ENGINE}
    for key,stamp in CHECKS.items():
        raw=(DOCS/f'stop-{key}.json').read_bytes()
        if sha256(raw).hexdigest()!=stamp:
            raise ValueError('Изменены контрольные примеры')
        rows=json.loads(raw)
        if any(type(r['stop']) is not bool for r in rows):
            raise ValueError('Нет ответа')
        group=result[key]=dict(n=len(rows),positive=sum(r['stop'] for r in rows),digest=stamp)
        for label,rule in [('original',course.original_stop),('second',course.stop_v2),('current',course.asks_to_stop)]:
            errors=[i for i,r in enumerate(rows,1) if r['stop']!=rule(r['line'])]
            missed=sum(rows[i-1]['stop'] for i in errors)
            group[label]=dict(missed=missed,false_stop=len(errors)-missed,errors=errors)
    original=(DOCS/'stop-review.json').read_bytes()
    if sha256(original).hexdigest()!='cd6d650664efd148c492353ad3400b31a671d1597d4f5e0b01163236f37f17d5':
        raise ValueError('Изменена предыдущая сверка')
    ref=json.loads(original)
    if ref['engine']!=V2 or any(result[k]['second']!=ref[k]['current'] or result[k]['original']!=ref[k]['original']
                                for k in ('probe','holdout')):
        raise ValueError('Изменились предыдущие измерения')
    return result


def audit(path):
    raw=path.read_bytes()
    run=json.loads(raw)
    if (run['seed']!=74523 or run['model']!='qwen2.5:14b-instruct' or not run['transfer'] or
        run['plan']!=dict(baseline=0,cadence=1,followup=1) or run['count']!=3 or run['version']!=8 or
        path.stem!=run['id'] or run['sources']!=studies.sources(True) or run['sources']['course.py']!=ENGINE):
        raise ValueError('Другой запуск')
    studies.verify_run(run)
    proof=reproduce(run)
    if proof['unique']!=run['unique_draws']:
        raise ValueError('Неверное число ответов')
    arms=[]
    for i,b in enumerate(run['branches']):
        visits=list(course_audit.check_course(b['episodes']))
        if len(visits)!=(2 if i<7 else 0):
            raise ValueError('Не все встречи')
        endings=Counter()
        for _,e,_ in visits:
            if e['session']['stop_policy']!=3:
                raise ValueError('Не совпадает правило')
            for f in e['frames']:
                if f['role']=='Клиент' and f.get('draw'):
                    reason='код' if f['intent']=='Завершить' else 'слова клиента' if course.asks_to_stop(f['line']) else None
                    if f.get('stop_reason')!=reason:
                        raise ValueError('Остановка не соответствует принятому правилу')
            endings[course_audit.ending(e)]+=1
        arms.append(dict(name=b['name'],visits=len(visits),stops=sum(e['session']['outcome'].startswith('Остановка')
                                                                for _,e,_ in visits),endings=dict(endings)))
    return dict(record=run['id'],sha256=sha256(raw).hexdigest(),replay=proof,model=run['model'],
                engine=ENGINE,arms=arms,**verify([slim(run)]))


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--record',type=Path)
    path=args.parse_args().record
    report=evaluate()
    print(save(DOCS/'stop-review3.json',report),report['final'])
    if path:
        results=audit(path)
        print(save(DOCS/'stop-run.json',results),results['replay'],results['arms'])
