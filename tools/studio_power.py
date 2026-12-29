"""Prospective design sensitivity for the ten-action holdout. No outcome files."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import fsum, isfinite, sqrt
from pathlib import Path
from tools.studio_trajectories import ACTIONS, fields, parse, require

PLAN='74124b89ca6fe406dd5c41570995f045228225c04a0bbbf16b152330eed7419c'
SIZES=(50,100,200,500,1000)
REPEATS=1000
EPS=1e-12


def normalized(seq,size):
    require(type(seq) is list and len(seq)==size)
    require(all(type(v) in (int,float) and 0<=v<=1e12 and isfinite(v) for v in seq))
    total=fsum(seq)
    require(total>0)
    return [v/total for v in seq]


def grouped(model):
    fields(model,'actions development pilot')
    require(model['actions']==list(ACTIONS) and len(ACTIONS)==10)
    base=normalized(model['development'],10)
    rows=model['pilot']
    require(type(rows) is list and len(rows)==10 and all(type(r) is list and len(r)==10 for r in rows))
    probabilities=normalized(sum(rows,[]),100)
    groups=defaultdict(float)
    for idx,p in enumerate(probabilities):
        if not p:
            continue
        actual,guess=divmod(idx,10)
        # Difference between the 50/50 forecast and the fixed reference.
        diff=0.25-0.75*fsum(v*v for v in base)+0.5*base[guess]+base[actual]-int(actual==guess)
        groups[round(diff,14)]+=p
    return sorted(groups.items())


def example(skew,accuracy):
    base=[.55]+[.05]*9 if skew else [.1]*10
    return dict(actions=list(ACTIONS),development=base,
                pilot=[[p*(accuracy if i==j else (1-accuracy)/9) for j in range(10)]
                       for i,p in enumerate(base)])


def wilson(success,n):
    z=1.95996398454
    center=(success+z*z/2)/(n+z*z)
    half=z*sqrt(success*(1-success/n)+z*z/4)/(n+z*z)
    return [max(0.,center-half),min(1.,center+half)]


def simulate(model,n,seed,repeats=REPEATS):
    import numpy as np
    require(type(n) is int and 2<=n<=100000 and type(repeats) is int and repeats>0)
    losses,probs=zip(*grouped(model))
    d=np.array(losses)
    rng=np.random.Generator(np.random.PCG64(seed))
    trials=rng.multinomial(n,probs,size=repeats)
    passed=0
    for counts in trials:
        used=counts>0
        active=d[used]
        if (sum(counts*d)-min(active))/(n-1)>=-EPS:
            continue
        # At most 125 of the 5000 bootstrap averages may be nonnegative.
        draws=rng.multinomial(n,counts[used]/n,size=5000)
        upper_fail=np.count_nonzero(np.sum(draws*active,axis=1)/n>=-EPS)
        passed+=int(upper_fail<=125)
    return dict(n=n,expected_delta=fsum(x*p for x,p in zip(losses,probs)),
                pass_rate=passed/repeats,simulation_interval=wilson(passed,repeats))


def report():
    import numpy as np
    plan=Path(__file__).resolve().parents[1]/'docs/studio/v7/power-plan.md'
    require(sha256(plan.read_bytes()).hexdigest()==PLAN)
    results=[]
    for skew in [False,True]:
        for score in ([350,400,450] if skew else [325,350,400,450]):
            model=example(skew,score/1000)
            cells=[simulate(model,n,[72601,int(skew),n,score]) for n in SIZES]
            results.append(dict(skew=skew,accuracy=score/1000,results=cells))
    return dict(synthetic=True,plan=PLAN,numpy=np.__version__,repeats=REPEATS,
                program=sha256(Path(__file__).read_bytes()).hexdigest(),scenarios=results)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot',type=Path)
    parser.add_argument('--example',action='store_true')
    a=parser.parse_args()
    require(not(a.pilot and a.example))
    if a.pilot:
        model=parse(a.pilot.read_bytes())
        out=dict(simulation=True,repeats=REPEATS,
                 results=[simulate(model,n,[72601,2,n]) for n in SIZES])
    elif a.example:
        out=example(True,.4)
    else:
        out=report()
    print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2))
