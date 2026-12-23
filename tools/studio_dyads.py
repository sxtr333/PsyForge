"""One fixed next-interval task. Only group statistics leave the analysis."""
from pathlib import Path
from hashlib import sha256
import math
import random
import tarfile
import tempfile
import argparse
from statistics import fmean
from tools.studio_empathy import save

DOCS = Path(__file__).resolve().parents[1] / 'docs/studio/v7'
PLAN = 'cf62003cece9a1b94c61ac2f6a0e5f88d57e5041d80324c3490319380e0fde1e'
SOURCE = 'fefc9fb43b7cc012d558fdb0beb3098dbbd1ff20b380d18d736561b6c0aba6eb'
COLUMNS = dict(rate=[0], last=[0,1], base=[0,1,2,3], self_history=[0,1,4],
               no_stress_history=[0,1,2,3,4], history=[0,1,2,3,4,5])


def load(archive):
    import pyreadr
    if sha256(archive.read_bytes()).hexdigest()!=SOURCE:
        raise ValueError('Ожидался архив CRAN DySeq 0.22')
    fields = [f'{prefix}{i:02}' for prefix in ('IKCB','DCCB') for i in range(1,49)]
    with tarfile.open(archive, 'r:gz') as f, tempfile.TemporaryDirectory() as work:
        path = Path(work)/'CouplesCope.RData'
        path.write_bytes(f.extractfile('DySeq/data/CouplesCope.RData').read())
        frame = pyreadr.read_r(str(path))['CouplesCope']
    if frame.shape!=(64,98) or list(frame.columns[1:97])!=fields:
        raise ValueError('Другая схема наблюдений')
    return frame[fields].to_numpy().reshape(64,2,48)


def split():
    order = sorted(range(64), key=lambda i: sha256(f'pf-dyad-74522-{i}'.encode()).digest())
    return order[:32], order[32:]


def features(stress, support):
    # Both slices end *before* target interval t.
    a,b = support[-1], stress[-1]
    return (1.,a,b,a*b,fmean(support[:-1]),fmean(stress[:-1]))


def design(data):
    import numpy as np
    if data.shape!=(64,2,48) or not np.isin(data,[0.,1.]).all():
        raise ValueError('Нужны полные двоичные последовательности')
    return np.array([[features(s[:t],d[:t]) for t in range(6,48)] for s,d in data])


def predict(train,y,test):
    import numpy as np
    x=train.reshape(y.size,-1)
    w=np.zeros(x.shape[1])
    ridge=np.eye(len(w))
    ridge[0,0]=0
    for _ in range(60):
        prob=1/(1+np.exp(-(x@w)))
        grad=x.T@(prob-y.ravel())+ridge@w
        if np.max(abs(grad))<1e-8:
            return 1/(1+np.exp(-(test@w)))
        w-=np.linalg.solve(x.T@((prob*(1-prob))[:,None]*x)+ridge,grad)
    raise ValueError('Оптимизация не сошлась')


def compare(base,model):
    import numpy as np
    gain=base-model
    by_pair=gain.mean(axis=1)
    rng=random.Random(74522)
    samples=np.array([rng.choices(range(len(gain)),k=len(gain)) for _ in range(10000)])
    ci=np.quantile(by_pair[samples].mean(axis=1),[.025,.975])
    return dict(gain=round(float(by_pair.mean()),8),ci=ci.round(8).tolist(),
                halves=[round(float(g.mean()),8) for g in np.split(gain,2,axis=1)],
                won=int((by_pair>0).sum()),lost=int((by_pair<0).sum()),tied=int((by_pair==0).sum()))


def evaluate(data):
    import numpy as np
    x=design(data)
    train,test=split()
    y_train=data[train,1,6:]
    forecasts={}
    shuffled=data.copy()
    shuffled[test,0]=data[test[1:]+test[:1],0]
    for name,ids in COLUMNS.items():
        if name=='history':
            both=np.concatenate((x[test],design(shuffled)[test]))
            forecasts[name],forecasts['rotated']=np.split(predict(x[train],y_train,both),2)
        else:
            forecasts[name]=predict(x[train][:,:,ids],y_train,x[test][:,:,ids])
    y=data[test,1,6:]
    losses={name:(p-y)**2 for name,p in forecasts.items()}
    models={}
    for name,loss in losses.items():
        models[name]=dict(brier=round(float(loss.mean()),8),prob=round(float(forecasts[name].mean()),8),
                          by_outcome=[round(float(loss[y==v].mean()),8) for v in (0,1)])
    return dict(plan=PLAN,archive=SOURCE,train_pairs=len(train),test_pairs=len(test),intervals=int(y.size),
                positive=int(y.sum()),models=models,
                primary=compare(losses['base'],losses['history']),
                secondary={name:compare(losses[name],losses['history'])
                           for name in ('rate','last','self_history','no_stress_history','rotated')})


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('archive',type=Path)
    if sha256((DOCS/'dyads-plan.md').read_bytes()).hexdigest()!=PLAN:
        raise ValueError('План изменён')
    report=evaluate(load(args.parse_args().archive))
    print(save(DOCS/'dyads.json',report))
    print(report)
