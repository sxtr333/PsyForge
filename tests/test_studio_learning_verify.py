"""Small synthetic checks for the standalone game verifier."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import studio_learning_verify as audit


class LearningVerifyTests(unittest.TestCase):
    def test_half_counts_as_cooperation(self):
        self.assertEqual(audit.matrix([.49, .50, .01, .5, 1], [0, 0, 1, 1, 1]), [[1, 1], [1, 2]])
        with self.assertRaises(ValueError):
            audit.matrix([.1], [0, 1])
        with self.assertRaises(ValueError):
            audit.matrix([float('nan')], [0])

    def test_ridge_stationarity(self):
        model = dict(intercept=0, weights={'s': 0}, penalty=10, samples=4)
        cases = [({'s': x}, y) for x in (-1, 1) for y in (0, 1)]
        audit.verify_fit(model, cases)
        with self.assertRaises(ValueError):
            audit.verify_fit(dict(model, weights={'s': .01}), cases)
        with self.assertRaises(ValueError):
            audit.verify_fit(model, cases[:-1])

    def test_interval_weights_people_not_groups(self):
        result = audit.uncertainty([.5, .5, -.25], ['x', 'x', 'y'])
        self.assertEqual(result['delta'], .25)
        self.assertEqual(result['interval'], [-.25, .5])
        self.assertEqual(result['leave_one_out'], [-.25, .5])
        with self.assertRaises(ValueError):
            audit.uncertainty([0, 1], ['x', 'x'])

    def test_edited_report_or_archive_fails(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'inputs'
            path.write_text('[1]')
            self.assertEqual(audit.load(path, audit.token([1])), [1])
            path.write_text('[0]')
            with self.assertRaises(ValueError):
                audit.load(path, audit.token([1]))
        with self.assertRaises(ValueError):
            audit.compare({'brier': .102}, {'brier': .101})

    def test_nonvarying_class_can_look_accurate(self):
        y = [0]*15 + [1]*5
        forecasts = dict(learned=[.25]*20, last=[0]*20, personal=[.5]*20)
        score, matrices = audit.summarize(forecasts, y, {'session': [1, 2]*10})
        self.assertEqual(matrices['learned'], [[15, 0], [5, 0]])
        self.assertEqual(score['models']['learned']['accuracy'], .75)
        self.assertEqual(score['models']['learned']['brier'], .1875)
        self.assertIsNone(score['changed'])
        self.assertEqual(score['stable']['n'], 15)
