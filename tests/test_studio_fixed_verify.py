"""Standalone toy data for verifying fixed-length first matches."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import studio_fixed_verify as verify


class FixedReplayTests(unittest.TestCase):
    def test_posterior_and_unsampled_states(self):
        fit = verify.frequencies([([0, 0, 1], 1), ([2, 3, 1], 0), ([0, 0, 2], 1)])
        self.assertAlmostEqual(fit['base'], 3/5)
        self.assertAlmostEqual(fit['pair'][1], (1+4*3/5)/6)
        self.assertAlmostEqual(fit['matrix'][0][1], (1+8*fit['pair'][1])/9)
        self.assertEqual(fit['matrix'][2][1], fit['pair'][1])
        self.assertEqual(fit['pair'][0], fit['base'])

    def test_confusion_rows_and_threshold(self):
        self.assertEqual(verify.confusion([.5, .1, .9, .8], [0, 0, 0, 1]), [[1, 2], [0, 1]])
        with self.assertRaises(ValueError):
            verify.confusion([.5], [0, 0])

    def test_paper_exclusion(self):
        p = dict(learned=[0]*10+[.25]*20, personal=[1]*10+[.5]*20)
        result = verify.by_paper(p, [0]*30, ['one']*10+['two']*20)
        self.assertEqual(result['one']['delta_without'], .25**2-.5**2)
        self.assertEqual(result['two']['delta_without'], -1)

    def test_first_round_links_and_hidden_label(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'toy.txt'
            def parse(last, other='x'):
                header = 'id oid session supergame horizon round r s t p coop'
                rows = [f'x y z 1 4 {i} 6 0 8 2 {last if i == 4 else 1}' for i in range(1, 5)]
                rows += [f'y {other} z 1 4 {i} 6 0 8 2 0' for i in range(1, 5)]
                rows.append('x y z 2 4 1 6 0 8 2 0')
                path.write_text('\n'.join([header, *rows]).replace(' ', '\t'))
                return verify.first_matches(path, verify.sha256(path.read_bytes()).hexdigest(), {4})
            first, second = parse(0), parse(1)
            self.assertEqual(first['x'][0], second['x'][0])
            self.assertEqual(first['x'][0]['moves'], [2]*3)
            self.assertNotEqual(first['x'][1]['y'], second['x'][1]['y'])
            with self.assertRaises(ValueError):
                parse(1, 'q')
