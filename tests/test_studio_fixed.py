from unittest import TestCase
from tools import studio_fixed as f, studio_learning_panel as panel


def fake_rows():
    return [dict(id=a, oid=b, horizon='10', session='test', round=str(n), r='6', s='2',
                 t='8', p='4', coop=v)
            for a,b,v in [('1','2','0'),('2','1','1')] for n in range(1,11)]


class FixedTests(TestCase):
    def test_shrinkage(self):
        weights = f.fit([[[2,0,3],1], [[1,0,3],0], [[2,3,3],1]])
        self.assertEqual(weights['base'], .6)
        self.assertAlmostEqual(weights['pair'][3], (2+4*.6)/7)
        self.assertAlmostEqual(weights['matrix'][0][3], (1+8*weights['pair'][3])/10)
        self.assertEqual(weights['matrix'][2][3], weights['pair'][3])
        self.assertEqual(weights['pair'][1], weights['base'])

    def test_last_round_both_hidden(self):
        rows = fake_rows()
        x, y = f.split(rows)
        for r in rows:
            if r['round']=='10':
                r['coop']=str(1-int(r['coop']))
        after, labels = f.split(rows)
        self.assertEqual(x,after)
        self.assertEqual(x[0]['moves'],[1]*9)
        self.assertEqual(x[1]['moves'],[2]*9)
        self.assertNotEqual(y,labels)
        self.assertEqual(x[0]['S'],0)
        self.assertEqual(x[0]['T'],15)

    def test_bad_matches(self):
        for k,v in [('oid','1'),('p','6'),('session','another'),('round','2'),('coop','C')]:
            rows = fake_rows()
            rows[0][k]=v
            with self.assertRaises(ValueError):
                f.split(rows)
        with self.assertRaises(ValueError):
            f.split(fake_rows()[:-1])

    def test_frozen_replay(self):
        data = panel.reports()
        result = data['fixed']
        self.assertEqual(result['protocol'], f.protocol())
        self.assertEqual(sum(r['n'] for r in result['papers'].values()),118)
        self.assertTrue(all(r['delta_without']<0 for r in result['papers'].values()))
        for name, matrix in result['confusion'].items():
            self.assertEqual((matrix[0][0]+matrix[1][1])/118,result['models'][name]['accuracy'])
        for i in range(4):
            for j in range(4):
                item = dict(S=1,T=12,moves=[2]*7+[i,j])
                p = f.estimate(item,result['weights'],data['model']['learned'])
                self.assertEqual(p['learned'],result['weights']['matrix'][i][j])
                with self.assertRaises(ValueError):
                    f.estimate(dict(item,y=1), result['weights'],data['model']['learned'])
