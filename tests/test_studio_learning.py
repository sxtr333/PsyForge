"""Public experiments can be checked offline without copying participant files."""
import importlib.util
import unittest
from copy import deepcopy
from unittest.mock import patch
from psyforge.studio import choice_model as model
from tools import studio_learning as learning, studio_learning_score as score
from tools import studio_learning_transfer as transfer, studio_learning_panel as panel


def fake_pair():
    return [{'participant.code': name, 'session.code': 's', 'group.id': 'g',
             'subsession.round_number': str(n), 'player.choice': a, 'player.other_choice': b}
            for n in range(1, 11) for name, a, b in [('a', 'A', 'B'), ('b', 'B', 'A')]]


class LearningTest(unittest.TestCase):
    def test_no_future_inputs(self):
        rows = fake_pair()
        before, y = transfer.split(rows)
        for r in rows:
            if r['subsession.round_number'] == '10':
                r['player.choice'], r['player.other_choice'] = 'B', 'B'
            r['player.payoff_game'] = 100
            r['private'] = 'hidden'
        after, yy = transfer.split(rows)
        self.assertNotEqual(y, yy)
        self.assertEqual(before, after)
        weights = panel.reports()['model']
        for x, z in zip(before, after):
            self.assertEqual(set(x), {'S', 'T', 'history'})
            self.assertEqual(len(x['history']), 9)
            self.assertEqual(learning.probabilities(weights, x), learning.probabilities(weights, z))

    def test_bad_pairs_fail_closed(self):
        for column, value in [('player.other_choice','A'), ('player.choice','?'), ('session.code','x'),
                              ('group.id','other'), ('subsession.round_number','2')]:
            rows = fake_pair()
            rows[0][column] = value
            with self.assertRaises(ValueError):
                transfer.split(rows)
        with self.assertRaises(ValueError):
            transfer.split(fake_pair()[:-1])

    def test_training_only_sees_prior_rounds(self):
        item = transfer.split(fake_pair())[0][0]
        record = dict(session=1, item=item, y=1)
        old = list(learning.examples([record]))
        new = deepcopy(record)
        new['item']['history'][5][2:] = ['D', 'C']
        new['y'] = 0
        edited = list(learning.examples([new]))
        self.assertEqual(old[:4], edited[:4])
        self.assertEqual(old[4][1], edited[4][1])
        self.assertNotEqual(old[4][2], edited[4][2])
        self.assertNotEqual(old[5][1], edited[5][1])
        self.assertEqual([len(x[1]['history']) for x in old], list(range(1, 10)))

    def test_bad_features(self):
        x = transfer.split(fake_pair())[0][0]
        for item in (dict(x, y=1), dict(x, history=[]), dict(x, S=float('nan')),
                     dict(x, history=[[1, 2, 'C', '?']])):
            with self.assertRaises(ValueError):
                model.features(item)
        with self.assertRaises(ValueError):
            model.features(x, 'calibrated')
        with self.assertRaises(ValueError):
            model.predict({'mode':'situation', 'weights':{}}, x)

    def test_no_history_baseline(self):
        a, b = transfer.split(fake_pair())[0]
        weights = panel.reports()['model']
        self.assertEqual(model.predict(weights['situation'], a), model.predict(weights['situation'], b))
        self.assertNotEqual(model.predict(weights['learned'], a), model.predict(weights['learned'], b))

    def test_frozen_panel(self):
        panel.check_panel()
        r = panel.reports()
        self.assertEqual(r['model']['scripts'], learning.scripts())
        self.assertEqual(r['transfer']['protocol'], transfer.protocol())
        self.assertTrue(r['score']['advantage'])
        self.assertFalse(r['transfer']['advantage'])
        for entry in (r['score'], r['transfer']):
            for row in entry['models'].values():
                self.assertAlmostEqual(row['brier'], row['change_brier'])
        self.assertEqual(r['transfer']['models']['learned']['accuracy'], 153/228)

    def test_selection_keeps_sessions_intact(self):
        samples = [(g, {'group': g}, y, None) for g in range(10) for y in (0, 1)]
        def fake_fit(rows, mode, penalty):
            return {'seen': {r[0] for r in rows}, 'penalty': penalty}
        def fake_predict(fitted, item):
            self.assertNotIn(item['group'], fitted['seen'])
            self.assertEqual(len(fitted['seen']), 8)
            return .5
        with patch.object(model, 'fit', fake_fit), patch.object(model, 'predict', fake_predict):
            self.assertEqual(model.select(samples, 'learned')['penalty'], .1)

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'NumPy only required for training')
    def test_fit_constant_columns_and_known_rate(self):
        item = transfer.split(fake_pair())[0][0]
        examples = [(i, item, int(i % 4 == 0), None) for i in range(20)]
        fitted = model.fit(examples, 'learned', 10)
        self.assertAlmostEqual(model.predict(fitted, item), .25, places=6)
        with self.assertRaises(ValueError):
            model.fit(examples[:1], 'situation', 10)
