"""Exploratory transport of frozen first-move probabilities between two games."""
from math import isclose
from pathlib import Path
from statistics import fmean
import sys

from tools import studio_paired_choice as choice, studio_paired_repeat as repeat
from tools import studio_paired_score as first, studio_paired_repeat_score as second
from tools.studio_holdout import digest, read, require, sha, write
from tools.studio_paired_panel import DOCS, reports

PLAN = '95ee339f9ed59176e256ec606b313f490329547f175489ebad4084f4fe21a9f3'
CELLS = '5b8531736455f77b64eb08c05afb01fbb288c895a9557bc84db124d11554f543'


def transport(training, visible, actions):
    """Fixed source training only. No target labels or fitted target parameters."""
    return [first.empirical(training, actions.index(row['own']), actions.index(row['partner']))
            for row in visible]


def evaluate(target, data, table, report):
    source = 'repeat' if target == 'choice' else 'choice'
    actions = choice.ACTIONS if target == 'choice' else repeat.ACTIONS
    rows, sealed, _ = data[target]
    labels = sealed['testing']
    fitted = transport(sealed['training'], rows, actions)
    frozen = transport(data[source][1]['training'], rows, actions)
    errors = []
    for row, y, local, foreign in zip(rows, labels, fitted, frozen, strict=True):
        own, other = (actions.index(row[k]) for k in ('own', 'partner'))
        for game, model in ((target, local), (source, foreign)):
            cell = table[game][2*own+other]
            require((own, other) == (cell['self'], cell['partner']))
            require(model['joint'] == cell['joint'] and model['own'] == cell['personal'])
        values = dict(joint=local['joint'], own=local['own'],
                      foreign_joint=foreign['joint'], foreign_own=foreign['own'])
        errors.append((own != y['y'], {k:(p-y['y'])**2 for k,p in values.items()}))

    result = dict(source=source, target=target)
    for name, flag in [('overall', None), ('changed', True), ('stable', False)]:
        group = [v for change,v in errors if flag is None or flag == change]
        require(len(group) == report[name]['n'] and len(group) >= 10)
        values = {k:fmean(v[k] for v in group) for k in group[0]}
        for k in ('own', 'joint'):
            require(isclose(values[k], report[name]['brier'][k], rel_tol=0, abs_tol=1e-14))
        result[name] = dict(n=len(group), brier=values)

    for name, reference in [('partner', 'foreign_own'), ('local', 'joint')]:
        delta = [v['foreign_joint'] - v[reference] for _, v in errors]
        if target == 'choice':
            comparison = first.contrast(delta, labels)
        else:
            comparison = second.compare(delta, labels)
            comparison['broader'] = second.cluster(delta, labels, 'block')
        comparison.pop('passes')  # Post hoc, no confirmation decision.
        result[name] = comparison
    return result


def calculate(folder):
    require(sha((DOCS/'paired-transfer-plan.md').read_bytes()) == PLAN)
    reports_by_game = reports()
    table = read(DOCS/'paired-scenarios.json')
    require(digest(table) == CELLS)
    data = dict(choice=choice.derive(folder/'fields.csv'), repeat=repeat.derive(folder/'cleandata.dta'))
    for key, (_, _, receipt) in data.items():
        require(receipt == reports_by_game[key]['stamp']['manifest'])
    return dict(exploratory=True, plan=PLAN, scenarios=CELLS, program=sha(Path(__file__).read_bytes()),
                targets={k:evaluate(k, data, table, reports_by_game[k]) for k in data})


if __name__ == '__main__':
    results = calculate(Path(sys.argv[1]))
    dest = DOCS/'paired-transfer.json'
    if dest.exists():
        require(results == read(dest))
    else:
        write(dest, results)
    print(digest(results))
    for key, r in results['targets'].items():
        print(key, r['overall'], r['changed'], r['stable'])
        for name in ('partner', 'local'):
            c = r[name]
            print(name, c['delta'], c['interval'], c.get('broader', {}).get('interval'))
