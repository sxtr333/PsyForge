"""Cross-fitted risk of onset or offset, with all windows of a couple kept together."""
from pathlib import Path
import math
import argparse
from tools import studio_dyads as d

PLAN='04784fd9d5589abfd452a4e20adebd362c6e57eab28fb9be1c20a2e5b3807875'


def run_length(prefix):
    n=0
    for v in reversed(prefix):
        if v!=prefix[-1]:
            break
        n+=1
    return n


def blocks():
    train,test=d.split()
    order=train+test
    for i in range(0,len(order),8):
        yield order[:i]+order[i+8:],order[i:i+8]


def predictors(data):
    import numpy as np
    x=d.design(data)
    time=np.broadcast_to(np.eye(42),(64,42,42))
    lengths=np.log([[[run_length(v[:t]) for v in pair] for t in range(6,48)] for pair in data])
    return np.concatenate([x[:,:,[0,2,4,5]],time,lengths],axis=2)


def top_fifth(p,y):
    import numpy as np
    k=math.ceil(len(p)/5)
    threshold=np.sort(p)[-k]
    above=p>threshold
    tied=p==threshold
    hits=y[above].sum()+(k-above.sum())*y[tied].mean()
    return k,float(hits)


def forecasts(data):
    import numpy as np
    x=predictors(data)
    previous=data[:,1,5:-1]
    result={name:np.full((64,42),np.nan) for name in ('rate','base','duration')}
    for train,test in blocks():
        for state in (0,1):
            train_mask=previous[train]==state
            test_mask=previous[test]==state
            target=(data[train,1,6:][train_mask]!=state).astype(float)
            z=x[train][train_mask]
            q=x[test][test_mask]
            if not len(q):
                continue
            if len(np.unique(target))!=2:
                raise ValueError('Недостаточно переходов')
            rows,cols=np.where(test_mask)
            pairs=np.array(test)[rows]
            result['rate'][pairs,cols]=target.mean()
            result['base'][pairs,cols]=d.predict(z[:,:-2],target,q[:,:-2])
            result['duration'][pairs,cols]=d.predict(z,target,q)
    if not all(np.isfinite(p).all() for p in result.values()):
        raise ValueError('Пропуски в оценках')
    return result


def evaluate(data):
    import numpy as np
    p=forecasts(data)
    previous=data[:,1,5:-1]
    y=(previous!=data[:,1,6:]).astype(float)
    losses={name:(values-y)**2 for name,values in p.items()}
    delta=losses['base']-losses['duration']
    def r(value):
        return round(float(value),8)
    pairs=delta.mean(axis=1)
    report=dict(archive=d.SOURCE,plan=PLAN,pairs=len(data),intervals=int(y.size),gain=r(delta.mean()),
                brier={k:r(v.mean()) for k,v in losses.items()},won=int((pairs>0).sum()),
                lost=int((pairs<0).sum()),folds=[r(delta[test].mean()) for _,test in blocks()])
    for state,name in enumerate(('onset','offset')):
        mask=previous==state
        sub=report[name]=dict(n=int(mask.sum()),changes=int(y[mask].sum()),frequency=r(y[mask].mean()))
        for model,values in p.items():
            top=[top_fifth(values[test][mask[test]],y[test][mask[test]]) for _,test in blocks() if mask[test].any()]
            k=sum(n for n,_ in top)
            hits=sum(n for _,n in top)
            sub[model]=dict(prob=r(values[mask].mean()),brier=r(losses[model][mask].mean()),
                            selected=k,expected_hits=r(hits),precision=r(hits/k),recall=r(hits/sub['changes']))
    return report


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('archive',type=Path)
    if d.sha256((d.DOCS/'dyads-switch-plan.md').read_bytes()).hexdigest()!=PLAN:
        raise ValueError('План изменён')
    report=evaluate(d.load(args.parse_args().archive))
    print(d.save(d.DOCS/'dyads-switch.json',report))
    print(report)
