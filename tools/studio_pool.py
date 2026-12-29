"""Out-of-group, nonnegative stacking of forecasts for K mutually exclusive actions."""
from collections import Counter, defaultdict
from itertools import combinations
from math import fsum, isfinite
from tools.studio_trajectories import require

EXPERTS = ('base','personal','last','transition','memory','context','interaction','qwen')
ARMS = dict(full=EXPERTS, without_qwen=EXPERTS[:-1],
            context_only=('base','context'), history_only=EXPERTS[:4])
RIDGE = .001


def index(v,k):
    require(type(v) is int and 0 <= v < k)
    return v


def sample(events,past,qwen,k):
    require(2<=len(past)<=6 and len(events)==len(past)+1)
    require(all(isinstance(x,frozenset) and x and all(type(v) is str and v for v in x) for x in events))
    return tuple(events),tuple(index(a,k) for a in past),index(qwen,k)


def distribution(counts):
    total=fsum(counts)
    require(total>0 and all(isfinite(v) and v>=0 for v in counts))
    return [v/total for v in counts]


def similarity(a,b):
    n=len(a&b)
    return n/(len(a)+len(b)-n)


def point(k,x):
    return [float(i==x) for i in range(k)]


def experts(train,queries,k):
    """Rows are ((observed event tokens, past decisions, Qwen code), outcome)."""
    require(train and k>=2)
    freq=[0]*k
    transitions=defaultdict(lambda:[0]*k)
    contexts=defaultdict(Counter)
    for (events,past,_),y in train:
        freq[index(y,k)]+=1
        transitions[past[-1]][y]+=1
        contexts[events[-1]][y]+=1
    base=distribution(freq)
    cache={}
    result=[]
    for events,past,qwen in queries:
        target=events[-1]
        if target not in cache:
            near=base.copy()
            for event,counts in contexts.items():
                weight=similarity(event,target)**4
                for y,n in counts.items():
                    near[y]+=weight*n
            cache[target]=distribution(near)
        context=cache[target]
        personal=[0]*k
        memory=base.copy()
        for event,y in zip(events[:-1],past,strict=True):
            personal[y]+=1
            memory[y]+=similarity(event,target)**2
        interaction=distribution([p*(n+b) for p,n,b in zip(context,personal,base)])
        transition=distribution([n+10*p for n,p in zip(transitions[past[-1]],base)])
        result.append(dict(base=base,personal=distribution(personal),last=point(k,past[-1]),
                           transition=transition,memory=distribution(memory),context=context,
                           interaction=interaction,qwen=point(k,qwen)))
    return result


def oof(rows,groups,k):
    require(len(rows)==len(groups) and len(set(groups))>=2)
    predictions=[None]*len(rows)
    for held in sorted(set(groups)):
        train=[r for r,g in zip(rows,groups) if g!=held]
        ids=[i for i,g in enumerate(groups) if g==held]
        for i,p in zip(ids,experts(train,[rows[i][0] for i in ids],k),strict=True):
            predictions[i]=p
    return predictions


def solve(a,b):
    """Positive definite Gram matrix with ridge, solved by elimination."""
    r=[list(row)+[v] for row,v in zip(a,b,strict=True)]
    for i,row in enumerate(r):
        pivot=row[i]
        require(pivot>0 and isfinite(pivot))
        r[i]=[v/pivot for v in row]
        for j in range(len(r)):
            if j!=i:
                mul=r[j][i]
                r[j]=[x-mul*y for x,y in zip(r[j],r[i])]
    return [row[-1] for row in r]


def weights(forecasts,ys,names):
    # Minimise w'G w - 2 b'w. Enumerate at most 255 faces of the simplex.
    n=len(ys)
    require(n and len(forecasts)==n and len(set(names))==len(names))
    b={a:fsum(p[a][y] for p,y in zip(forecasts,ys))/n for a in names}
    g={(a,c):fsum(x*y for p in forecasts for x,y in zip(p[a],p[c],strict=True))/n
       + RIDGE*(a==c) for a in names for c in names}
    for size in range(1,len(names)+1):
        for active in combinations(names,size):
            h=[[g[a,c] for c in active] for a in active]
            raw=solve(h,[b[a] for a in active])
            shift=solve(h,[1.]*size)
            nu=(fsum(raw)-1)/fsum(shift)
            candidate=[x-nu*y for x,y in zip(raw,shift)]
            if min(candidate)<-1e-10:
                continue
            w=dict.fromkeys(names,0.)
            w.update(zip(active,distribution([max(0.,x) for x in candidate])))
            # KKT stationarity for positive weights and one-sided bound on all others.
            residual={a:fsum(g[a,c]*w[c] for c in names)-b[a]+nu for a in names}
            if min(residual.values())>=-1e-9 and all(abs(residual[a])<=1e-9 for a in active):
                return w
    raise ValueError('Не удалось подтвердить минимум ошибки на обучении')


def fit(train,groups,k):
    preds=oof(train,groups,k)
    y=[label for _,label in train]
    return {key:weights(preds,y,names) for key,names in ARMS.items()}


def blend(p,w):
    require(abs(fsum(w.values())-1)<1e-9 and all(v>=0 for v in w.values()))
    return distribution([fsum(p[name][i]*v for name,v in w.items()) for i in range(len(p['base']))])


def predict(train,queries,k,fitted):
    require(set(fitted)==set(ARMS) and all(set(fitted[a])==set(names) for a,names in ARMS.items()))
    methods=dict(fitted,old=dict(base=.5,qwen=.5),qwen=dict(qwen=1.),base=dict(base=1.),
                 personal=dict(personal=1.))
    rows=experts(train,queries,k)
    return {key:[blend(p,w) for p in rows] for key,w in methods.items()}


def error(p,y):
    require(abs(fsum(p)-1)<1e-9 and all(0<=x<=1 for x in p))
    index(y,len(p))
    return fsum((v-(i==y))**2 for i,v in enumerate(p))


def metrics(probabilities,ys):
    k=len(probabilities[0])
    counts=[[0]*k for _ in range(k)]
    losses=[]
    for p,y in zip(probabilities,ys,strict=True):
        require(len(p)==k)
        losses.append(error(p,y))
        counts[y][p.index(max(p))]+=1
    return dict(brier=fsum(losses)/len(ys),accuracy=sum(counts[i][i] for i in range(k))/len(ys),
                matrix=counts)
