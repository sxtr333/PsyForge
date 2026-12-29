import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
from tools import studio_leaders as m, studio_leaders_verify as audit


class GroupResponse(TestCase):
    def test_features_reject_future_round_and_bad_totals(self):
        for data in ([[1,4]]*7, [[1,4]]*5, [[10,9]]*6, [[0,61]]*6):
            with self.assertRaises(ValueError):
                m.features(data,True)

    def test_only_peers_change(self):
        past = [[i, i+30] for i in (2,2,4,3,3,6)]
        later = past[:-1]+[[6,51]]
        self.assertEqual(m.features(past,False),m.features(later,False))
        x,_ = m.features(later,True)
        self.assertAlmostEqual(x[10],.75)
        self.assertAlmostEqual(x[12],.25)
        self.assertAlmostEqual(x[13],-.45)
        self.assertEqual(x[6:9],[.2,.4,.4])

    def test_impossible_predictions(self):
        for level, impossible in [(0,0),(20,2)]:
            x,allowed = m.features([[level,level+30]]*6,True)
            beta = [[0.]*15 for _ in range(3)]
            beta[impossible][0] = 1000.
            p = m.probabilities(beta,x,allowed)
            self.assertEqual(p[impossible],0.)
            self.assertEqual(p,m.masked([.25,.25,.25],allowed))
            self.assertEqual(sum(p),1.)
            with self.assertRaises(ValueError):
                m.fit([[[level,level+30]]*6],[impossible],True)

    def test_fit_with_separate_derivative(self):
        past = [[[i, i+v] for i in [1,5,7,7,8,j]] for v in [10,30,50] for j in [0,10,20]]
        ys = [1,0,0,2,1,0,2,2,1]
        audit_rows = [([(a,b-a) for a,b in row],y) for row,y in zip(past,ys)]
        for social in (True,False):
            beta = m.fit(past,ys,social)
            self.assertLess(audit.gradient(audit_rows,beta,social),1e-7)
            beta[0][0] += .1
            with self.assertRaises(ValueError):
                audit.gradient(audit_rows,beta,social)

    def test_archive_substitution_and_seal(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            with ZipFile(folder/'original.zip','w') as z:
                z.writestr('study/result1/result1_data.dta',b'changed')
            with self.assertRaises(ValueError):
                m.prepare(folder)
            self.assertFalse((folder/'receipt').exists())
            (folder/'forecast').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'forecast seal'):
                audit.replay(folder,folder)

    def test_released_versions_and_results(self):
        report=json.loads((m.DOCS/'leaders.json').read_bytes())
        check=json.loads((m.DOCS/'leaders-verify.json').read_bytes())
        self.assertEqual(report['version'],m.version())
        self.assertEqual(report['forecast'],audit.FORECAST)
        self.assertEqual(check['forecast'],report['forecast'])
        self.assertTrue(check['verified'])
        for a,b in [('fixed','random'),('edge','interior'),('simultaneous','leader')]:
            for name, model in report['models'].items():
                scores=[report['segments'][s] for s in (a,b)]
                self.assertEqual(sum(d['n'] for d in scores),report['n'])
                self.assertAlmostEqual(sum(d['n']*d['models'][name]['brier'] for d in scores)/report['n'],
                                       model['brier'])
                for i,row in enumerate(model['matrix']):
                    for j,n in enumerate(row):
                        self.assertEqual(n,sum(d['models'][name]['matrix'][i][j] for d in scores))
