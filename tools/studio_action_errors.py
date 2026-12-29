"""Conditional per-action error ranges for an already sealed holdout."""
import argparse
from collections import Counter
import csv
from io import StringIO
import json
from pathlib import Path

from tools import studio_holdout as h
from tools.studio_disagreement import agreement

PLAN = 'acd76cd128b4c0af3d794a35003b27e93783574ce700668c7af431e7f024f2ca'
RAW = '708ca80e51a1ef35d7c1b73b71b535d8cf356d03935c78fb4d2440b141eaeee8'
METRICS = ('precision','recall','f1','accuracy')


def ratio(a,b):
    return a/b if b else None


def metrics(tp,fp,fn,tn):
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=ratio(tp,tp+fp),
                recall=ratio(tp,tp+fn),f1=ratio(2*tp,2*tp+fp+fn),
                accuracy=ratio(tp+tn,tp+fp+tn+fn))


def ranges(rows):
    """Rows are prediction, resolved label, set of allowed labels. All binary."""
    counts = Counter()
    lo = [0,0]
    hi = [0,0]
    for pred, outcome, allowed in rows:
        h.require(type(pred) is bool and type(outcome) is bool and outcome in allowed)
        h.require(all(type(x) is bool for x in allowed))
        counts[pred,outcome] += 1
        lo[pred] += min(allowed)
        hi[pred] += max(allowed)
    pos = counts[True,True] + counts[True,False]
    neg = counts[False,False] + counts[False,True]
    h.require(pos + neg > 0)
    def scores(tp,fn):
        return metrics(tp,pos-tp,fn,neg-fn)
    # For fixed predictions, each fraction is monotone in TP and FN.
    # All four corners retain defined extrema even if a denominator can vanish.
    corners = [scores(tp,fn) for tp in (lo[1],hi[1]) for fn in (lo[0],hi[0])]
    bounds = {}
    for k in METRICS:
        values = [row[k] for row in corners if row[k] is not None]
        bounds[k] = dict(min=min(values,default=None),max=max(values,default=None),
                         undefined_possible=len(values)<4)
    return dict(resolved=scores(counts[True,True],counts[False,True]),bounds=bounds,
                support=[sum(lo),sum(hi)],ambiguous=sum(hi)-sum(lo))


def score(data, labels, docs, design, nonce, checksum, plan, registration, record, key):
    verified = h.score(data,labels,docs,design,nonce,checksum,plan,registration,record,key)
    f = record['forecast']
    pred = f['results'][plan['model_plan']['primary']] if design['mode']=='panel' else f['predictions']
    resolved,_ = h.basic.check_labels(labels,pred)
    choices = {k:{resolved[k],labels['first']['actions'][k],labels['second']['actions'][k]}
               for k in pred}
    actions = {code:ranges((pred[k]==i,resolved[k]==code,{a==code for a in choices[k]})
                            for k in pred) for i,code in enumerate(h.ACTIONS)}
    return dict(verified_score=h.digest(verified),assessment=verified['assessment'],
                provenance_verified=False,actions=actions,n=len(pred),version=h.sha(Path(__file__).read_bytes()))


def audit(root,receipt,registration,key):
    def load(name):
        return h.read(root/(name+'.json'))
    result = score(load('input'),load('labels'),h.documents(root),load('design'),load('private')['nonce'],
                   receipt,load('plan'),registration,load('forecast'),key)
    h.require(result['verified_score']==h.digest(load('score')))
    return h.write(root/'action-errors.json',result)


def replay(path):
    docs = Path(__file__).resolve().parents[1]/'docs/studio/v7'
    h.require(h.sha((docs/'errors-plan.md').read_bytes())==PLAN)
    raw = path.read_bytes()
    h.require(h.sha(raw)==RAW)
    options = {'Apology':True,'Not Apology':False}
    all_rows, paired = [], []
    sources = {k:[] for k in ('Commit','Issue','Pull Request')}
    invalid = Counter()
    seen = set()
    a,b = {},{}
    mismatch = 0
    for r in csv.DictReader(StringIO(raw.decode('utf8'),newline=''),strict=True):
        ident = r['ID']
        h.require(ident and ident not in seen)
        seen.add(ident)
        pred,y = options[r['CLASSIFIER_LABEL']],options[r['AGREED_LABEL']]
        mismatch += pred != (int(r['NUM_APOLOGY_LEMMAS']) >= 1)
        row = (pred,y,{y})
        all_rows.append(row)
        sources[r['SOURCE']].append(row)
        v = r['RATER_1_LABEL']
        other = options[r['RATER_2_LABEL']]
        if v not in options:
            h.require(v in ('','Mp'))
            invalid[v or 'empty'] += 1
            continue
        a[ident],b[ident] = options[v],other
        paired.append((pred,y,{options[v],other,y}))
    h.require(len(seen)==1237)
    return dict(credit='Meyers & Meneely (2023), doi:10.5281/zenodo.10079441, CC BY 4.0. Recalculated aggregates.',
                archive=RAW,plan=PLAN,threshold_mismatch=mismatch,excluded=dict(invalid),
                overall=ranges(all_rows)['resolved'],sources={k:ranges(v)['resolved'] for k,v in sources.items()},
                agreement=agreement(a,b),paired=ranges(paired))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='mode',required=True)
    cmd.add_parser('replay').add_argument('path',type=Path)
    local = cmd.add_parser('audit')
    local.add_argument('folder',type=Path)
    for name in ('receipt','registration','key'):
        local.add_argument('--'+name,required=True)
    args = parser.parse_args()
    if args.mode=='audit':
        print(audit(args.folder,args.receipt,args.registration,args.key))
    else:
        print(json.dumps(replay(args.path),indent=2,allow_nan=False))
