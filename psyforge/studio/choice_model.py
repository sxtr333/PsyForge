"""Conditional game forecasts. Only the fitting step needs NumPy."""
from math import exp, fsum, isfinite
from statistics import fmean


def features(item, mode='learned', qwen=None):
    if set(item) != {'S', 'T', 'history'} or not 1 <= len(item['history']) <= 9:
        raise ValueError('Expected conditions and 1–9 past rounds')
    def payoffs(s, t):
        if not all(type(v) in (int, float) and isfinite(v) for v in (s, t)):
            raise ValueError('Invalid payoff')
        return (s - 5) / 5, (10 - t) / 5
    s, t = payoffs(item['S'], item['T'])
    history = item['history']
    if any(a not in ('C', 'D') or b not in ('C', 'D') for _, _, a, b in history):
        raise ValueError('Unknown action')
    own = [int(h[2] == 'C') for h in history]
    other = [int(h[3] == 'C') for h in history]
    past = [payoffs(a, b) for a, b, _, _ in history]
    personal, partner = fmean(own), fmean(other)
    if mode == 'calibrated':
        if type(qwen) not in (int, float) or not 0 <= qwen <= 1:
            raise ValueError('Missing 14B forecast')
        return dict(s=s, t=t, personal=personal, qwen=qwen)
    x = dict(s=s, t=t, both=s*t, safe=int(s > 0), attractive=int(t > 0),
             length=len(history))
    if mode == 'situation':
        return x
    if mode != 'learned':
        raise ValueError('Unexpected model')
    def conditional(i, v):
        sample = [y for y, pair in zip(own, past) if (pair[i] > 0) == (v > 0)]
        return (sum(sample) + 2*personal)/(len(sample) + 2)
    x.update(personal=personal, partner=partner, last=own[-1], other_last=other[-1],
             recent=fmean(own[-3:]), other_recent=fmean(other[-3:]),
             mutual=fmean(a*b for a, b in zip(own, other)),
             prev_s=fmean(a for a, _ in past), prev_t=fmean(b for _, b in past),
             own_s=personal*s, own_t=personal*t, other_s=partner*s, other_t=partner*t,
             similar_s=conditional(0, s), similar_t=conditional(1, t))
    return x


def predict(model, item, qwen=None):
    values = features(item, model['mode'], qwen)
    if values.keys() != model['weights'].keys():
        raise ValueError('Wrong feature set')
    z = model['intercept'] + fsum(v * model['weights'][k] for k, v in values.items())
    if not isfinite(z):
        raise ValueError('Invalid fitted model')
    return 1 / (1 + exp(-z)) if z >= 0 else exp(z) / (1 + exp(z))


def fit(samples, mode, penalty):
    """Ridge logistic regression via damped Newton steps. Return raw-scale weights."""
    import numpy as np
    if not isfinite(penalty) or penalty <= 0 or not samples:
        raise ValueError('Invalid training setup')
    rows = [features(item, mode, q) for _, item, _, q in samples]
    names = list(rows[0])
    y = np.asarray([v for _, _, v, _ in samples], dtype=float)
    if set(y) != {0, 1}:
        raise ValueError('Both binary classes required')
    data = np.array([list(row.values()) for row in rows], dtype=float)
    mu, scale = data.mean(0), data.std(0)
    scale[scale < 1e-10] = 1
    x = np.column_stack((np.ones(len(y)), (data-mu)/scale))
    w = np.zeros(x.shape[1])
    ridge = np.eye(len(w))*penalty
    ridge[0, 0] = 0
    def loss(a):
        return np.logaddexp(0, (1-2*y)*(x@a)).sum() + (a@ridge@a)/2
    for _ in range(60):
        p = np.exp(-np.logaddexp(0, -(x@w)))
        gradient = x.T@(p-y) + ridge@w
        hessian = x.T@((p*(1-p))[:, None]*x) + ridge
        step = np.linalg.solve(hessian, gradient)
        if step@gradient < 1e-12:
            break
        factor = 1
        while loss(w-factor*step) > loss(w) - 1e-4*factor*(step@gradient):
            factor /= 2
            if factor < 1e-10:
                raise ArithmeticError('Line search failed')
        w -= factor*step
    else:
        raise ArithmeticError('Convergence failed')
    beta = w[1:]/scale
    return dict(mode=mode, penalty=penalty, intercept=float(w[0]-beta@mu),
                weights=dict(zip(names, beta.tolist())), samples=len(samples))


def select(samples, mode):
    groups = sorted({g for g, *_ in samples})
    if len(groups) < 5:
        raise ValueError('Need at least five sessions')
    folds = [set(groups[i::5]) for i in range(5)]
    scores = {}
    for penalty in (0.1, 1, 10, 100, 1000):
        losses = []
        for held in folds:
            model = fit([row for row in samples if row[0] not in held], mode, penalty)
            losses.extend((predict(model, item)-y)**2 for g, item, y, _ in samples if g in held)
        scores[penalty] = fmean(losses)
    best = fit(samples, mode, min(scores, key=scores.get))
    best['cross_validation'] = {str(k): v for k, v in scores.items()}
    return best
