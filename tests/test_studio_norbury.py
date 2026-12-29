"""Norbury protocol checks with generated trials and public aggregates only."""
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from tools import studio_norbury as study


def rows():
    return [dict(uid='person', ID='code', taskNo=str(t), trialNo=str(i),
                 group='planning', condition='baseline' if t == 1 else 'planning',
                 trialReward1='4', trialReward2='1', trialEffortPropMax1='0.55',
                 trialEffortPropMax2='0.35', choice='route 1' if i%2 else 'route 2',
                 higherEffChosen=str(i%2)) for t in (1, 2) for i in range(44)]


class NorburyTest(unittest.TestCase):
    def test_routes_and_reward_sign(self):
        row = rows()[0]
        self.assertEqual(study.trial(row), ([3, .2, .55, 0], 0))
        row.update(trialEffortPropMax2='.75', higherEffChosen='1')
        self.assertEqual(study.trial(row), ([-3, .2, .75, 1], 1))
        for change in (dict(choice='route 1'), dict(trialEffortPropMax1='.75'),
                       dict(choice='route 3'), dict(higherEffChosen='0')):
            with self.assertRaises(ValueError):
                study.trial(row | change)

    def test_incomplete_duplicate_changed_group_or_identity_rejected(self):
        data = rows()
        broken = [data[:-1], data + [data[-1]]]
        for change in (dict(trialNo='44'), dict(group='control',condition='control'),
                       dict(condition='baseline'), dict(ID='other'), dict(uid='other')):
            broken.append(data[:-1] + [data[-1] | change])
        for records in broken:
            with self.assertRaises(ValueError):
                study.extract(records)

    def test_treatment_outcomes_and_order_do_not_affect_predictors(self):
        data = rows()
        _, visible, hidden = study.extract(data)
        for row in data[44:]:
            row.update(choice='route 1', higherEffChosen='1', arbitrary='secret')
        _, other_visible, other_hidden = study.extract(reversed(data))
        self.assertNotEqual(hidden, other_hidden)
        self.assertEqual(visible, other_visible)
        self.assertEqual(set(visible[0]), {'history', 'offers', 'group'})
        self.assertTrue(all(len(v)==4 for v in visible[0]['offers']))
        with self.assertRaises(ValueError):
            list(study.features(visible[0] | {'outcomes':hidden[0]}))

    def test_smoothing_and_ablation(self):
        item = study.extract(rows())[1][0]
        item['history'][0][0] = -1
        item['offers'][1][0] = -2
        a,b,*_ = study.features(item)
        self.assertAlmostEqual(a['similar'], 24/47)
        self.assertEqual(b['similar'], .5)
        self.assertAlmostEqual(a['full'][9], 6/11)
        self.assertEqual(a['no_history'], [3,.2,.55,0,3*.2,1,3,.2])
        self.assertEqual(a['no_group'], a['full'][:10])
        self.assertEqual(a['personal'], .5)

    def test_penalty_does_not_shrink_intercept(self):
        w = study.fit([[2]]*8,[0]*2+[1]*6)
        self.assertAlmostEqual(study.logit(w['coef'][0]), .75)
        self.assertEqual(w['coef'][1],0)
        self.assertLess(w['gradient'],1e-7)
        self.assertEqual(study.solve([[2,1],[1,1]],[4,3]), [1,2])

    def test_threshold_and_participant_aggregation(self):
        case = study.extract(rows())[1][0]
        samples = [case, case | {'group':'control'}]
        answers, predictions = [], []
        for i, x in enumerate(samples):
            key = study.sha(study.encode(x))
            answers.append(dict(key=key, y=[i]*44))
            ps = {m:[.5]*44 for m in (*study.METHODS,'similar','personal')}
            ps['full'] = [float(i)]*44
            predictions.append(dict(key=key,probabilities=ps))
        result = study.summarize(samples, answers, predictions)
        self.assertEqual(result['confusion']['personal'],[[0,44],[0,44]])
        self.assertEqual(result['comparisons']['personal']['interval'],[-.25,-.25])
        self.assertTrue(result['advantage'])
        with self.assertRaises(ValueError):
            study.summarize(samples, answers[::-1], predictions)

    def test_immutable_receipt(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'receipt'
            key = study.save(path, {'a':1})
            with self.assertRaises(FileExistsError):
                study.save(path, {'a':2})
            path.write_bytes(b'{}')
            with self.assertRaises(ValueError):
                study.read(path,key)

    def test_published_result(self):
        locked = study.read(study.DOCS/'norbury-forecast.json',
                            'e578a3d1771f75f1f5824499dc0511622aaa10a7d1366682737bd98f85f16ce3')
        r = study.read(study.DOCS/'norbury.json',
                       '064b20702c426c9882c372f41d3f75d266a6cf8621ca3cc51b06648dd424ab05')
        for k in ['receipt','forecast','protocol']:
            self.assertEqual(locked[k],r[k])
        self.assertEqual(study.protocol(),locked['protocol'])
        self.assertEqual(study.sha(study.encode(r['weights'])),locked['weights'])
        self.assertTrue(set(r).isdisjoint({'forecasts','outcomes','inputs','history'}))
        n = r['overall']['people']
        self.assertEqual(n,102)
        for m, matrix in r['confusion'].items():
            self.assertEqual(sum(map(sum,matrix)),44*n)
            self.assertAlmostEqual(r['overall']['brier'][m],sum(
                g['people']*g['brier'][m] for g in r['by_group'].values())/n)
            if m != 'full':
                self.assertAlmostEqual(r['comparisons'][m]['delta'],
                                       r['overall']['brier']['full']-r['overall']['brier'][m])
        self.assertTrue(r['advantage'])
        self.assertLess(r['comparisons']['personal']['interval'][1],0)
        self.assertLess(r['comparisons']['personal']['leave_max'],0)
