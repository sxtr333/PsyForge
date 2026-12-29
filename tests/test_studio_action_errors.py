from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_action_errors as e
from tests import test_studio_holdout as cases

h=e.h


class ErrorTests(TestCase):
    def test_exact_intervals(self):
        # Every combination of three examples. Enumerate all admissible reference labels.
        states=list(product((False,True),({False},{True},{False,True})))
        for sample in product(states,repeat=3):
            out=e.ranges((p,min(s),s) for p,s in sample)
            expected=[]
            predictions,options=zip(*sample)
            for labels in product(*options):
                tp=sum(x and y for x,y in zip(predictions,labels))
                n=sum(predictions)
                m=sum(labels)
                expected.append(dict(precision=tp/n if n else None,recall=tp/m if m else None,
                    f1=2*tp/(n+m) if n+m else None,accuracy=sum(x==y for x,y in zip(predictions,labels))/3))
            for metric in e.METRICS:
                values=[row[metric] for row in expected if row[metric] is not None]
                self.assertEqual(out['bounds'][metric],dict(min=min(values,default=None),
                    max=max(values,default=None),undefined_possible=len(values)<len(expected)))

    def test_validity(self):
        for bad in ([],[(True,False,{True})],[(1,False,{False})]):
            with self.assertRaises(ValueError):
                e.ranges(bad)

    def test_locked_result(self):
        for mode in ('basic','panel'):
            helper=cases.Holdout()
            helper.setUp()
            args=helper.run_blind(cases.fixture(mode))
            out=e.score(*args)
            self.assertEqual(out['assessment'],'synthetic')
            self.assertEqual(len(out['actions']),10)
            self.assertEqual(sum(x['resolved']['tp']+x['resolved']['fn'] for x in out['actions'].values()),2)
            self.assertEqual(sum(x['resolved']['tp']+x['resolved']['fp'] for x in out['actions'].values()),2)
            self.assertEqual(out['verified_score'],h.digest(h.score(*args)))
            args[1]['first']['actions']['2']='Другое'
            with self.assertRaises(ValueError):
                e.score(*args)

    def test_published(self):
        p=Path('docs/studio/v7')
        r=h.read(p/'errors.json')
        self.assertEqual(r['plan'],h.sha((p/'errors-plan.md').read_bytes()))
        for key in ['tp','fp','fn','tn']:
            self.assertEqual(r['overall'][key],sum(x[key] for x in r['sources'].values()))
        self.assertEqual(r['overall']['tp']+r['overall']['fn'],365)
        self.assertEqual(r['agreement']['n']+sum(r['excluded'].values()),1237)
        self.assertAlmostEqual(r['overall']['f1'],728/878)
        with TemporaryDirectory() as d:
            f=Path(d)/'wrong'
            f.write_bytes(b'unknown')
            with self.assertRaises(ValueError):
                e.replay(f)
