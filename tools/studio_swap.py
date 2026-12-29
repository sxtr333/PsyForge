"""Is an eligible person's own history more informative than equal-length alternatives?"""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from tools import studio_adaptive as adaptive, studio_holdout as h, studio_pool as pool
from tools.studio_holdout import ACTIONS, digest, require, sha

PLAN = '612258c2bbf888be8bc475b3bfe45c05fd56db64dea967d02dc597f5870460fe'
K = len(ACTIONS)


def alternatives(train, cases, weights, original):
    require(set(weights)==set(pool.ARMS['without_qwen']) and len(original)==len(cases))
    by_length = defaultdict(list)
    for j,(_,history,_) in enumerate(cases):
        by_length[len(history)].append(j)
    rows = []
    for i,(events,past,_) in enumerate(cases):
        # Donors supply only previous event tokens and actions. Keep the recipient's target.
        ids = by_length[len(past)]
        if len(ids)==1:
            rows.append(None)
            continue
        queries = [pool.sample(cases[j][0][:-1]+events[-1:], cases[j][1], 0, K) for j in ids]
        forecasts = [pool.blend(p,weights) for p in pool.experts(train,queries,K)]
        own = forecasts[ids.index(i)]
        require(own == original[i], 'Нарушено соответствие исходному прогнозу')
        others = [p for j,p in zip(ids,forecasts,strict=True) if j!=i]
        changed = any(abs(a-b)>1e-10 for p in others for a,b in zip(p,own,strict=True))
        rows.append(dict(changed=changed, n=len(others),
                         loss=[fmean(pool.error(p,k) for p in others) for k in range(K)]))
    return rows


def lock(data, public, receipt, plan, registration, proof, locked, record, key, extra, seal):
    require(sha(adaptive.PROTOCOL.with_name('swap-plan.md').read_bytes())==PLAN)
    require(digest(extra)==seal and extra==adaptive.predict(
        data,public,receipt,plan,registration,proof,locked,record,key))
    train = [(adaptive.observation(r,0),ACTIONS.index(r['action'])) for r in data['development']]
    cases = [adaptive.observation(r,0) for r in data['test']]
    rows = alternatives(train,cases,proof['weights']['without_qwen'],extra['predictions']['without_qwen'])
    return dict(protocol=PLAN, source=sha(Path(__file__).read_bytes()), seal=seal, rows=rows)


def summarize(rows, forecasts, ys):
    require(len(rows)==len(forecasts['without_qwen'])==len(forecasts['context_only'])==len(ys))
    ids = [i for i,v in enumerate(rows) if v is not None]
    if not ids:
        return None
    own = fmean(pool.error(forecasts['without_qwen'][i],ys[i]) for i in ids)
    context = fmean(pool.error(forecasts['context_only'][i],ys[i]) for i in ids)
    other = fmean(rows[i]['loss'][ys[i]] for i in ids)
    return dict(own=own,other=other,context=context,delta=own-other,vs_context=own-context)


def score(files, public, receipt, plan, registration, proof, locked, record, key, extra, seal, swap, checksum):
    data,labels,docs,design,nonce=files
    require(digest(swap)==checksum and public==h.receipt(*files))
    require(swap==lock(data,public,receipt,plan,registration,proof,locked,record,key,extra,seal))
    review=adaptive.score(data,labels,docs,design,nonce,receipt,plan,registration,record,key,proof,locked,extra,seal)
    ids=[r['id'] for r in data['test']]
    final,_=h.basic.check_labels(labels,ids)
    rows=swap['rows']
    eligible=[r for r in rows if r is not None]
    audits = {'final':final, **{k:labels[k]['actions'] for k in ('first','second')}}
    result = {k:summarize(rows,extra['predictions'],[ACTIONS.index(v[i]) for i in ids])
              for k,v in audits.items()}
    return dict(assessment=review['assessment'],provenance_verified=False,source=digest(review),
                protocol=PLAN,checksum=checksum,total=len(ids),eligible=len(eligible),
                excluded=len(ids)-len(eligible),swaps=sum(r['n'] for r in eligible),
                changed_fraction=fmean(r['changed'] for r in eligible) if eligible else None,results=result)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=('lock','score'))
    p.add_argument('folder',type=Path)
    for flag in ('receipt','registration','lock','key','seal','swap'):
        p.add_argument('--'+flag,required=flag!='swap')
    a=p.parse_args()
    root=a.folder
    def load(stem):
        return h.read(root/(stem+'.json'))
    if a.stage=='lock':
        names={'input.json','receipt.json','plan.json','forecast.json','adaptive-lock.json','adaptive-forecast.json'}
        inputs=h.OperatorFiles(root,names)
        load=inputs.load
    args=(load('receipt'),a.receipt,load('plan'),a.registration,load('adaptive-lock'),a.lock,
          load('forecast'),a.key,load('adaptive-forecast'),a.seal)
    if a.stage=='lock':
        return inputs.save('swap-lock.json',lock(load('input'),*args))
    require(a.swap)
    files=(load('input'),load('labels'),h.documents(root),load('design'),load('private')['nonce'])
    result=score(files,*args,load('swap-lock'),a.swap)
    require(result['source']==digest(load('adaptive-score')))
    return h.write(root/'swap-score.json',result)


if __name__=='__main__':
    print(main())
