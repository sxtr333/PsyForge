"""Independent replay from the Bang archive. The accuracy-only extension is post hoc."""
import argparse
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from tools.studio_learning_verify import compare, load, require, token, uncertainty

RECEIPT = '349cdca2d47e8ec71b411b2e07bb81cf4035670d4c546003c5d806bc59a319a2'
FORECAST = '238a752f6dca3db4813ce4dda9d1a3bdd799e502e5787373f23e0400dc807593'
NAMES = ['own', 'accuracy', 'order', 'peer_accuracy', 'peer']


def reconstruct(path, digest):
    import numpy as np
    from scipy.io import loadmat
    require(hashlib.sha256(path.read_bytes()).hexdigest() == digest)
    with ZipFile(path) as archive:
        data = loadmat(io.BytesIO(archive.read('article-confidence-matching-master/Data/exp4-S.mat')),
                       simplify_cells=True)['data']
    ids = sorted(np.unique(data['sbjID']).tolist(),
                 key=lambda i: hashlib.sha256(f'pf-confidence-v1/{i}'.encode()).digest())
    require(len(ids) == 38)
    rank = {uid: i for i, uid in enumerate(ids)}
    idx = np.lexsort((data['trial'], data['session'], [rank[i] for i in data['sbjID']]))

    def cube(field):
        return data[field][idx].reshape(38, 4, 240)

    require((cube('sbjID') == np.array(ids)[:, None, None]).all())
    require((cube('trial') == np.arange(1, 241)).all())
    require((cube('session') == np.arange(1, 5)[:, None]).all())
    codes = cube('condition')[:, :, 0]
    require((cube('condition') == codes[:, :, None]).all())
    require((np.sort(codes) == [1, 2, 3, 4]).all())
    own, partner = cube('sbjConfidence'), cube('otherConfidence')
    valid = own != 0
    require(((cube('sbjChoice') == 1.5) == ~valid).all())
    require(np.isin(cube('sbjChoice')[valid], [1, 2]).all())
    require(np.isin(own[valid], range(1, 7)).all() and np.isin(partner, range(1, 7)).all())
    acc, other = cube('sbjAcc'), cube('otherAcc')
    require(np.isin(acc, [0, 1]).all() and np.isin(other, [0, 1]).all())
    conditions = [[float(v[codes == k].mean()) for v in (partner, other)] for k in range(1, 5)]
    c, a = zip(*conditions)
    require(max(c[::2]) < min(c[1::2]) and max(a[:2]) < min(a[2:]))

    def early(v):
        return v[:, :, :20].mean(axis=2, where=valid[:, :, :20])

    require(valid[:, :, :20].any(2).all() and valid[:, :, 120:].any(2).all())
    x = np.stack([early(v) for v in (own, acc, cube('session'), other, partner)], axis=2)
    y = own[:, :, 120:].mean(axis=2, where=valid[:, :, 120:])
    return x, y, codes, int((~valid).sum()), conditions


def ridge(x, y, width):
    """Solve the augmented least squares problem directly, including penalty rows."""
    import numpy as np
    train = x[:19, :, :width].reshape(-1, width)
    mean, sd = train.mean(0), train.std(0)
    design = np.vstack(((train - mean) / sd, np.sqrt(10) * np.eye(width)))
    target = np.r_[y[:19].ravel() - y[:19].mean(), np.zeros(width)]
    coef = np.linalg.lstsq(design, target, rcond=None)[0] / sd
    bias = y[:19].mean() - mean @ coef
    return (dict(coef=dict(zip(NAMES, coef.tolist())), bias=float(bias)),
            np.clip(x[19:, :, :width] @ coef + bias, 1, 6))


def replay(d):
    import numpy as np
    rec = load(d/'receipt', RECEIPT)
    forecasts = load(d/'predictions', FORECAST)
    score = load(d/'score.json')
    require(score['forecast'] == FORECAST and score['receipt'] == forecasts['receipt'] == RECEIPT)
    compare(rec['protocol'], score['protocol'])
    x, y, codes, missing, conditions = reconstruct(d/'bang.zip', rec['protocol']['archive'])
    require(missing == score['missing'] == rec['missing'])
    xs, ys = [], []
    for a, b, c in zip(x, y, codes):
        rows = [dict(zip(NAMES, r.tolist())) for r in a]
        for row in rows:
            row['order'] = int(row['order'])
        xs.append(rows)
        ys.append([dict(key=token(row), condition=int(k), y=float(v)) for row, k, v in zip(rows, c, b)])
    compare([[a, b] for a, b in zip(xs[:19], ys[:19])], load(d/'development', rec['development']))
    compare(xs[19:], load(d/'inputs', rec['inputs']))
    compare(ys[19:], load(d/'targets', rec['targets']))
    weights = dict(base=float(y[:19].mean()))
    p = dict(base=np.full((19, 4), weights['base']), early=x[19:, :, 0])
    for k, n in [('personal', 3), ('full', 5)]:
        weights[k], p[k] = ridge(x, y, n)
    compare(weights, forecasts['weights'])
    compare(weights, score['weights'])
    compare([[dict(key=ys[i+19][j]['key'], p={k: float(v[i, j]) for k, v in p.items()})
              for j in range(4)] for i in range(19)], forecasts['predictions'])

    def interval(v):
        return uncertainty(v.tolist(), range(len(v)))

    def contrast(v):
        ordered = np.take_along_axis(v, codes[-len(v):].argsort(axis=1), axis=1)
        return ordered @ np.array([-.5, .5, -.5, .5])

    for k, v in [('early', x[:, :, 0]), ('late', y), ('observed', y[19:])]:
        compare(interval(contrast(v)), score[k])
    errors = {k: v - y[19:] for k, v in p.items()}
    mse = {k: (v**2).mean(1) for k, v in errors.items()}
    compare({k: dict(mse=float(mse[k].mean()), mae=float(abs(errors[k]).mean()),
                     contrast=float(contrast(v).mean())) for k, v in p.items()}, score['models'])
    tests = {k: interval(mse['full'] - v) for k, v in mse.items() if k != 'full'}
    compare(tests, score['comparisons'])
    main = tests['personal']
    require(score['advantage'] == (max(main['interval'] + main['leave_one_out']) < 0))
    _, extra = ridge(x, y, 4)
    loss = ((extra - y[19:])**2).mean(1)
    return dict(verified=True, partner_confidence_accuracy_by_condition=conditions,
                exploratory=dict(personal_plus_peer_accuracy_mse=float(loss.mean()),
                                 full_minus_accuracy=interval(mse['full'] - loss)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    print(json.dumps(replay(parser.parse_args().directory), indent=2))
