from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
import unittest
from tools import studio_power as p, studio_trajectories as scoring


class Planning(unittest.TestCase):
    def test_matches_registered_scoring(self):
        for skew in [False,True]:
            model=p.example(skew,.4)
            base=model['development']
            for y,g in [(0,0),(1,1),(0,1),(2,0),(4,8)]:
                with self.subTest(skew=skew,y=y,g=g):
                    model['pilot']=[[int(i==y and j==g) for j in range(10)] for i in range(10)]
                    record=dict(plan=dict(n=2,bootstrap=5000,seed=73043),base=base,
                                predictions=dict(a=g,b=g))
                    real=scoring.metrics(record,dict(a=p.ACTIONS[y],b=p.ACTIONS[y]))
                    [(d,v)]=p.grouped(model)
                    self.assertAlmostEqual(real['delta'],d)
                    self.assertEqual(v,1)

    def test_privacy_and_shape(self):
        for change in [dict(extra='secret'),dict(actions=list(reversed(p.ACTIONS))),
                       dict(development=[0]*10),dict(development=[True]*10),
                       dict(pilot=[[0]*10]*10),dict(pilot=[[1]*9]*10),
                       dict(pilot=[[float('nan')]*10]*10)]:
            with self.assertRaises(ValueError):
                p.grouped(p.example(False,.5)|change)

    def test_synthetic_only(self):
        root=Path(p.__file__).resolve().parents[1]
        obj=p.parse((root/'docs/studio/v7/power-grid.json').read_bytes())
        self.assertTrue(obj['synthetic'])
        self.assertEqual(obj['program'],sha256(Path(p.__file__).read_bytes()).hexdigest())
        self.assertEqual(obj['plan'],sha256((root/'docs/studio/v7/power-plan.md').read_bytes()).hexdigest())
        self.assertEqual(len(obj['scenarios']),7)
        for s in obj['scenarios']:
            self.assertEqual([row['n'] for row in s['results']],list(p.SIZES))
            for row in s['results']:
                lo,hi=row['simulation_interval']
                self.assertTrue(0<=lo<=row['pass_rate']<=hi<=1)
                if not s['skew']:
                    self.assertAlmostEqual(row['expected_delta'],.325-s['accuracy'])

    @unittest.skipUnless(find_spec('numpy'),'optional NumPy')
    def test_extremes_and_replay(self):
        for accuracy in [0.,1.]:
            self.assertEqual(p.simulate(p.example(False,accuracy),50,765,20)['pass_rate'],accuracy)
        args=p.example(True,.4),50,12345,50
        self.assertEqual(p.simulate(*args),p.simulate(*args))

    def test_binomial_crosscheck(self):
        from tools.studio_power_exact import exact
        root=Path(p.__file__).resolve().parents[1]
        grid=p.parse((root/'docs/studio/v7/power-grid.json').read_bytes())
        for scenario in grid['scenarios']:
            if scenario['skew']:
                continue
            for cell in scenario['results']:
                estimate=exact(cell['n'],scenario['accuracy'])
                self.assertLess(abs(estimate-cell['pass_rate']),.05)
        self.assertAlmostEqual(exact(100,.4),.33024,places=5)
        self.assertAlmostEqual(exact(50,1.),1.)
        self.assertEqual(exact(50,0.),0.)
