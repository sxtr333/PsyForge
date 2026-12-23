"""Re-evaluate fixed pairs and publish an optional, read-only view of the last turn."""
from collections import Counter
import json
import re
from tools import studio_intentions as exp
from tools.studio_intentions import DOCS,ROOT,parse,encode,require,sha,save

JS=ROOT/'psyforge/studio/static/course7.js'


def load(name):
    return parse((DOCS/(name+'.json')).read_bytes())


def check_labels(rows,result):
    require(set(result)=={r['id'] for r in rows})
    require(all(v in exp.LABELS for v in result.values()))
    return dict(Counter(result.values()))


def baseline(rows):
    items=[dict(id=r['key'],method=exp.METHODS[r['tech']],example=exp.INTENTIONS[r['tech']][1],line=r['line'])
           for r in rows]
    require(items==load('plans-input'))
    return {k:check_labels(items,load('plans-'+k)) for k in ('a','b')}


def audit(key):
    record=load('intentions-fixed')
    rows=exp.verify(record,key)
    stats=exp.summarize(rows,record,key)
    require(stats==load('intentions-score'))
    blind=exp.blind(rows,record)
    require(blind==load('intentions-blind'))
    ratings=[load('intentions-'+k) for k in ('a','b')]
    for labels in ratings:
        check_labels(blind,labels)
    answers=list(exp.output(rows,record))
    report=dict(fixed=key,baseline=baseline(rows),ratings=[sha(encode(r)) for r in ratings],groups={})
    comparisons=[]
    for arm in 'ABC':
        group=[r for r in answers if r['arm']==arm]
        counts=Counter()
        for row in group:
            k=row['key']
            a,b=[labels[k] for labels in ratings]
            counts['n']+=1
            counts['agree']+=a==b
            counts['both_plan']+=a==b=='plan'
            counts['both_absent']+=a==b=='absent'
            counts['both_unsure']+=a==b=='unsure'
            counts['both_plan_rule_no']+=a==b=='plan' and row['outcome']!='plan'
            counts['neither_plan_rule_yes']+='plan' not in (a,b) and row['outcome']=='plan'
        report['groups'][arm]=dict(counts)
    index={(r['pair'],r['arm']):r for r in answers}
    for row in sorted(rows,key=lambda r:(r['record'],r['method'],r['episode'])):
        pair=dict(record=row['record'],method=row['method'],episode=row['episode'],tech=row['tech'],
                  question=row['question'],variant=exp.PROMPTS[row['tech']]+exp.CHOICE,answers=[])
        for arm in 'ABC':
            answer=index[row['key'],arm]
            pair['answers'].append(dict(line=answer['line'],outcome=answer['outcome'],
                                        ratings=[label[answer['key']] for label in ratings]))
        comparisons.append(pair)
    report['history']=repeats(rows,answers)
    return report,comparisons


def repeats(rows,answers):
    archives={name:parse((ROOT/'runs/studio'/(name+'.json')).read_bytes()) for name in exp.RECORDS}
    history={}
    for row in rows:
        prior=archives[row['record']]['branches'][row['method']]['episodes'][:row['episode']]
        current=prior[-1]['frames'][:-2]
        past=[f for e in prior[:-1] for f in e['frames']]
        available=row['original']['view']
        def visible(pairs,frames):
            lines={s for k,s in pairs if k=='Клиент'}
            require(lines<={exp.course.excerpt(f['line']) for f in frames if f['role']=='Клиент'})
            return lines
        now=visible(available['разговор'][:-1],current)
        old=visible([turn for item in available['прошлые_встречи'] for turn in item['слова']],past)
        history[row['key']]=now|old
    duplicates={row['key'] for row in rows if row['line'] in history[row['key']]}
    def count(group):
        return dict(n=len(group),repeated=sum(r['line'] in history[r['pair']] for r in group),
                    plans=sum(r['outcome']=='plan' for r in group))
    return {arm:dict(all=count([r for r in answers if r['arm']==arm]),
                     first_only=count([r for r in answers if r['arm']==arm and r['pair'] not in duplicates]))
            for arm in 'ABC'}


def generated(source,report,comparisons):
    value=json.dumps(comparisons,ensure_ascii=False,separators=(',',':'))
    text,n=re.subn(r'(?m)^const finalTurnPairs=.*$',lambda _:'const finalTurnPairs='+value,source)
    require(n==1 and report==load('intentions-review'))
    return text


if __name__=='__main__':
    import sys
    report,comparisons=audit(sys.argv[1])
    print(save(DOCS/'intentions-review.json',report),report)
    src=JS.read_text()
    result=generated(src,report,comparisons)
    if src!=result:
        JS.write_text(result)
