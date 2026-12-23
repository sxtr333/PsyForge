"""Exploratory time adjustment on the already inspected DySeq split."""
import argparse
from pathlib import Path
from tools import studio_dyads as d

PLAN='b59e019c33d4535b9a55bc3f6b1a965460fc2838e488f6c069dcb424feb6f899'


def forecast(data):
    import numpy as np
    x=d.design(data)
    train,test=d.split()
    y_train=data[train,1,6:]
    time=np.broadcast_to(np.eye(42),(64,42,42))
    out={}
    for name in ('base','no_stress_history','history'):
        z=np.concatenate((x[:,:,d.COLUMNS[name]],time),axis=2)
        if name!='history':
            out[name]=d.predict(z[train],y_train,z[test])
    shuffled=[]
    for i in range(1,len(test)):
        counter=z[test].copy()
        counter[:,:,4:6]=np.roll(counter[:,:,4:6],i,axis=0)
        shuffled.append(counter)
    p=d.predict(z[train],y_train,np.array([z[test],*shuffled]))
    out['history'],out['rotations']=p[0],p[1:]
    return out


def evaluate(data):
    import numpy as np
    p=forecast(data)
    _,test=d.split()
    y=data[test,1,6:]
    change=y!=data[test,1,5:-1]
    losses={name:(values-y)**2 for name,values in p.items()}
    losses['rotations']=losses['rotations'].mean(axis=0)
    gain=losses['base']-losses['history']
    def describe(mask):
        return dict(n=int(mask.sum()),gain=round(float(gain[mask].mean()),8),
                    base=round(float(losses['base'][mask].mean()),8),
                    history=round(float(losses['history'][mask].mean()),8))
    return dict(plan=PLAN,archive=d.SOURCE,test_pairs=len(test),intervals=int(y.size),
                brier={k:round(float(v.mean()),8) for k,v in losses.items()},
                vs_history={k:d.compare(v,losses['history']) for k,v in losses.items() if k!='history'},
                change=describe(change),stable=describe(~change),
                windows=[dict(start=int(ix[0])+7,end=int(ix[-1])+7,gain=round(float(gain[:,ix].mean()),8))
                         for ix in np.array_split(np.arange(42),4)])


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('archive',type=Path)
    if d.sha256((d.DOCS/'dyads-time-plan.md').read_bytes()).hexdigest()!=PLAN:
        raise ValueError('План изменён')
    data=d.load(args.parse_args().archive)
    d.save(d.DOCS/'dyads.json',d.evaluate(data))
    report=evaluate(data)
    print(d.save(d.DOCS/'dyads-time.json',report))
    print(report)
