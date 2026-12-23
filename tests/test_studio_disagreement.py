from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import studio_disagreement as d
from tests.test_studio_memory_control import frozen


def toy(first, second, arbiter):
    def row(name, values):
        return dict(rater=name, actions={str(i):d.ACTIONS[v] for i,v in enumerate(values) if v is not None})
    return dict(first=row('a', first), second=row('b', second), adjudication=row('c', arbiter))


class DisagreementTests(unittest.TestCase):
    def test_exact_on_all_combinations(self):
        labels = toy([0,1,0,0], [1,0,1,0], [0,0,2,None])
        pred = {str(i):[1,0,0]+[0]*(len(d.ACTIONS)-3) for i in range(4)}
        ref = {k:[0,1,0]+[0]*(len(d.ACTIONS)-3) for k in pred}
        spec = dict(seed=8, bootstrap=200)
        results = d.limits(pred, ref, labels, spec)
        brute = []
        for combo in product([0,1], [1,0], [0,1,2], [0]):
            obs = {str(i):d.ACTIONS[v] for i,v in enumerate(combo)}
            changes = sum(a != b for a,b in zip(combo, [0,0,2,0]))
            brute.append((changes, d.memory.compare(pred, ref, obs, spec)))
        for key, op in [('low',min), ('high',max)]:
            for field in ('delta','leave_one_out_max'):
                self.assertEqual(results[key][field], op(r[field] for _,r in brute))
            for i in (0,1):
                self.assertEqual(results[key]['interval'][i], op(r['interval'][i] for _,r in brute))
        self.assertEqual(results['changes_to_lose_mean'], min(i for i,r in brute if r['delta'] >= 0))
        self.assertEqual(results['changes_to_lose_mean'], 2)

    def test_unanimous_or_opposite(self):
        a,b = dict(x=1,y=1), dict(x=0,y=0)
        self.assertIsNone(d.agreement(a,a)['kappa'])
        self.assertEqual(d.agreement(a,b)['kappa'], 0)
        self.assertEqual(d.agreement(dict(x=0,y=1),dict(x=1,y=0))['kappa'], -1)
        p = dict.fromkeys(('0','1'), [1]+[0]*(len(d.ACTIONS)-1))
        q = dict.fromkeys(p, [0,1]+[0]*(len(d.ACTIONS)-2))
        labels = toy([0,0], [0,0], [None,None])
        for x,y,n in ((p,q,None),(q,p,0)):
            r = d.limits(x,y,labels,dict(seed=7,bootstrap=100))
            self.assertEqual(r['low'], r['high'])
            self.assertEqual(r['changes_to_lose_mean'], n)

    def test_archive_and_substitutions(self):
        demo = d.read(d.PLAN.with_name('disagreement-demo.json'))
        for mode, expected in demo['modes'].items():
            args = frozen(mode)
            self.assertEqual(d.score(*args), expected)
            self.assertFalse(expected['provenance_verified'])
            self.assertEqual(expected['assessment'], 'synthetic')
            self.assertEqual(expected['raters']['kappa'], 1/3)
            for key in ('rater','actions','history','subject','family','nonce'):
                self.assertNotIn('"'+key+'"',d.memory.h.encode(expected).decode())
            for i in (5,7,9,11):
                bad = deepcopy(args)
                bad[i] = '0'*64
                with self.assertRaises(ValueError):
                    d.score(*bad)

    def test_custodian_command(self):
        data,labels,docs,design,nonce,receipt,plan,registration,record,key,proof,memory = frozen('basic')
        with TemporaryDirectory() as name:
            root = Path(name)
            for k in docs:
                (root/(k+'.txt')).write_text('synthetic '+k)
            for param, value in dict(input=data,labels=labels,design=design,private=dict(nonce=nonce),
                                     plan=plan,forecast=record,**{'memory-lock':proof}).items():
                d.write(root/(param+'.json'),value)
            args = ['audit',name,'--receipt',receipt,'--registration',registration,
                    '--key',key,'--memory',memory,'--version']
            with patch('sys.argv',args+['0'*64]), self.assertRaises(ValueError):
                d.main()
            with patch('sys.argv',args+[d.digest(d.version())]):
                self.assertEqual(d.main(), d.digest(d.read(root/'disagreement.json')))
                with self.assertRaises(FileExistsError):
                    d.main()
