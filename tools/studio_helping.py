"""Forecast a subsequent report of helping, strictly separating fitting from scoring."""
import argparse
from math import exp, fsum, isfinite
from pathlib import Path
from statistics import fmean
from tools import studio_helping_inputs as src, studio_learning_score as scoring
from tools.studio_cooperation import check, encode, save, sha
from tools.studio_learning_inputs import read
from tools.studio_learning_verify import matrix

CREDIT = ('E. Pronizius et al. (2024) https://doi.org/10.1038/s41598-024-75261-z. '
          'B. S. Siepe et al. (2026) https://doi.org/10.3758/s13428-026-03112-y. '
          'openESM 0049 v1.1.0 https://doi.org/10.5281/zenodo.17385554, metadata v2.2.0. '
          'Filtered, summarized and modeled under https://creativecommons.org/licenses/by/4.0/.')
FEATURES = dict(history=src.PAST, context=src.PAST+src.CONTEXT, learned=src.PAST+src.CONTEXT+src.MOOD)


def program():
    return {p.name:sha(p.read_bytes()) for p in map(Path,(__file__,scoring.__file__,src.__file__))}


def fit(rows, names):
    import numpy as np
    x = np.array([[row[k] for k in names] for row, _ in rows], dtype=float)
    y = np.array([y for _,y in rows], dtype=float)
    check(set(y) == {0,1} and np.isfinite(x).all())
    mu, scale = x.mean(0), x.std(0)
    scale[scale < 1e-10] = 1
    z = np.column_stack([np.ones(len(x)),(x-mu)/scale])
    penalty = np.diag([0]+[10]*len(names))
    w = np.zeros(z.shape[1])
    for _ in range(100):
        p = np.exp(-np.logaddexp(0,-z@w))
        g = z.T@(p-y)+penalty@w
        if np.max(np.abs(g)) < 1e-8:
            break
        step = np.linalg.solve(z.T@((p*(1-p))[:,None]*z)+penalty,g)
        w -= step
    else:
        raise ArithmeticError('No convergence')
    coef = w[1:]/scale
    return dict(bias=float(w[0]-coef@mu), coefficients=dict(zip(names,coef.tolist())))


def predict(weights, x):
    z = weights['bias']+fsum(x[k]*v for k,v in weights['coefficients'].items())
    check(isfinite(z))
    return 1/(1+exp(-z)) if z>=0 else exp(z)/(1+exp(z))


def probabilities(models, x, q):
    src.valid(x)
    check(type(q) in (int,float) and 0<=q<=1)
    result = dict(qwen=q, base=models['base'], last=x['last'], personal=x['personal'])
    for name, fields in FEATURES.items():
        check(set(models[name]['coefficients']) == set(fields))
        result[name] = predict(models[name],x)
    return result


def inputs(root,receipt,qwen):
    blind=root/'blind'
    metadata=read(blind/'receipt',receipt)
    check(metadata['protocol']==src.version())
    training=read(root/'training',metadata['training'])
    test=read(blind/'inputs',metadata['inputs'])
    outputs=read(blind/'qwen',qwen)
    settings=outputs['settings']
    check(outputs['receipt']==receipt and settings['model_digest']==src.MODEL
          and settings['prompt']==src.TASK and settings['protocol']==src.PLAN)
    for item,p in zip(test,outputs['predictions'],strict=True):
        check(p['key']==sha(encode(item)))
    for x,y in training:
        src.valid(x)
        check(y in (0,1))
    check(len(training)==metadata['counts']['training'] and len(test)==metadata['counts']['test'])
    return metadata,training,test,outputs


def forecast(root,receipt,qwen):
    _,training,test,outputs=inputs(root,receipt,qwen)
    models={name:fit(training,fields) for name,fields in FEATURES.items()}
    models['base']=fmean(y for _,y in training)
    predictions=[dict(key=p['key'],p=probabilities(models,x,p['p']))
                 for x,p in zip(test,outputs['predictions'],strict=True)]
    return dict(receipt=receipt,qwen=qwen,models=models,program=program(),predictions=predictions)


def score(root,receipt,qwen,forecast_key):
    metadata,training,test,outputs=inputs(root,receipt,qwen)
    sealed=read(root/'predictions',forecast_key)
    check(sealed['receipt']==receipt and sealed['qwen']==qwen and sealed['program']==program())
    weights=sealed['models']
    check(weights['base']==fmean(y for _,y in training))
    targets=read(root/'outcomes',metadata['outcomes'])
    ps,ys=[],[]
    for item,p,q,y in zip(test,sealed['predictions'],outputs['predictions'],targets,strict=True):
        check(p['key']==y['key']==q['key'] and p['p']==probabilities(weights,item,q['p']))
        ps.append(p['p'])
        ys.append(y['y'])
    stats=scoring.evaluate(ps,ys,dict(person=list(range(len(ys)))))
    main=stats['comparisons']['history']['person']
    stats.update(primary='history',advantage=main['interval'][1]<0 and max(main['leave_one_out'])<0,
                 confusion={k:matrix([p[k] for p in ps],ys) for k in ps[0]})
    return dict(**stats,weights=weights,program=program(),receipt=receipt,qwen=qwen,forecast=forecast_key,
                metadata=metadata,settings=outputs['settings'],credit=CREDIT)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['fit','score'])
    parser.add_argument('directory',type=Path)
    parser.add_argument('receipt')
    parser.add_argument('qwen')
    parser.add_argument('--forecast')
    args=parser.parse_args()
    if args.stage=='fit':
        print(save(args.directory/'predictions',forecast(args.directory,args.receipt,args.qwen)))
    else:
        print(save(args.directory/'score.json',score(args.directory,args.receipt,args.qwen,args.forecast)))
