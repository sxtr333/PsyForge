"""Pair a blind reading of actions with verified Qwen replies, preserving disagreements."""
from collections import Counter
import json
import re
from tools import studio_intention_echo as e
from tools.studio_intention_review import JS, load
from tools.studio_trajectories import require

KEY='91aa409c62eb4ccbfc231cc57800070fabb57af8f8a586f5808b237143d84b76'
LABELS=('clarify','other','unsure')


def audit():
    data=load('intention-echo-fixed')
    inputs=e.verify(data,KEY)
    require(e.compare(data,KEY)==load('intention-echo-score'))
    items=e.blind(data,inputs)
    require(items==load('intention-echo-blind'))
    ids={i['id'] for i in items}
    require(len(ids)==40)
    ratings=[load('intention-echo-'+suffix) for suffix in 'ab']
    for labels in ratings:
        require(set(labels)==ids and set(labels.values())<=set(LABELS))
    counts={arm:Counter() for arm in 'ABCD'}
    paired=Counter()
    groups=[]
    for case in inputs:
        group=dict(episode=case['episode'],event=case['request']['view']['ситуация'],
                   plan=case['plan']['line'],samples=[])
        for r in data['results']:
            if r['episode']!=case['episode']:
                continue
            sample={}
            for arm in 'ABCD':
                v=r['answers'][arm]
                key=e.sha(e.encode([v['draw'],e.PLAN]))[:12]
                a,b=[labels[key] for labels in ratings]
                sample[arm]=dict(line=v['line'],intent=v['intent'],ratings=[a,b])
                c=counts[arm]
                code=v['intent']=='Уточнить'
                c['n']+=1
                c['agree']+=a==b
                c['code']+=code
                c['both_clarify']+=a==b=='clarify'
                c['both_other']+=a==b=='other'
                c['both_unsure']+=a==b=='unsure'
                c['code_and_both_clarify']+=code and a==b=='clarify'
                c['code_and_both_other']+=code and a==b=='other'
            group['samples'].append(sample)
            left,right=sample['B'],sample['C']
            paired['n']+=1
            paired['changed_code']+=left['intent']!=right['intent']
            paired['changed_line']+=left['line']!=right['line']
            labels=[s['ratings'] for s in (left,right)]
            if all(a==b and a!='unsure' for a,b in labels):
                paired['decisive_pairs']+=1
                paired['gained']+=labels[0][0]=='other' and labels[1][0]=='clarify'
                paired['lost']+=labels[0][0]=='clarify' and labels[1][0]=='other'
        groups.append(group)
    return dict(fixed=KEY,ratings=[e.sha(e.encode(v)) for v in ratings],groups=counts,BC=paired),groups


def generated(source,groups):
    value=json.dumps(groups,ensure_ascii=False,separators=(',',':'))
    result,n=re.subn(r'(?m)^const echoPairs=.*$',lambda _:'const echoPairs='+value,source)
    require(n==1)
    return result


if __name__=='__main__':
    report,groups=audit()
    print(e.save(e.DOCS/'intention-echo-review.json',report),report)
    src=JS.read_text()
    result=generated(src,groups)
    if src!=result:
        JS.write_text(result)
