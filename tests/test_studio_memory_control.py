from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import studio_memory_control as m
from tests.test_studio_holdout import fixture

h=m.h


def frozen(mode):
    a=h.read(m.PROTOCOL.with_name('holdout-demo.json'))['modes'][mode]
    args=[*fixture(mode)[:-1],a['nonce'],a['receipt'],a['plan'],a['registration'],a['record'],a['key']]
    proof=m.lock(args[0],h.receipt(*args[:5]),*args[5:8])
    return [*args,proof,h.digest(proof)]


class MemoryControls(unittest.TestCase):
    def test_hand_calculation(self):
        data=fixture('basic')[0]
        s=m.controls(data)
        self.assertEqual(s['previous']['2'][:3],[.5,0,.5])
        self.assertEqual(s['personal']['2'][:3],[.5,.25,.25])
        self.assertEqual(s['transition']['2'][0],1)
        data['development'][0]['action']=m.ACTIONS[1]
        data['development'][0]['history'][-1]['action']=m.ACTIONS[0]
        data['test'][1]['history'][-1]['action']=m.ACTIONS[4]
        s=m.controls(data)
        self.assertEqual(s['transition']['2'][:2],[6/11,5/11])
        self.assertEqual(s['transition']['3'][:2],[.5,.5])
        for rows in s.values():
            for probs in rows.values():
                self.assertAlmostEqual(sum(probs),1)
                self.assertGreaterEqual(min(probs),0)

    def test_hidden_changes_do_not_change_control(self):
        for mode in h.ENGINES:
            a=frozen(mode)
            a[1]['adjudication']['actions']['3']='Уйти'
            pub=h.receipt(*a[:5])
            reg=h.register(a[0],pub,h.digest(pub),h.offline_api(a[6]['model_plan'],mode))
            lock=m.lock(a[0],pub,h.digest(pub),reg,h.digest(reg))
            self.assertNotEqual(lock['receipt'],a[10]['receipt'])
            self.assertEqual(lock['controls'],a[10]['controls'])

    def test_tampering(self):
        a=frozen('panel')
        for index,fn in [(0,lambda x:x['test'][0]['history'][0].update(action='Уйти')),
                         (8,lambda x:x['forecast']['base'].reverse()),
                         (10,lambda x:x.update(controls='0'*64)),
                         (10,lambda x:x.update(protocol='9'*64)),
                         (10,lambda x:x.update(runner='9'*64))]:
            bad=deepcopy(a)
            fn(bad[index])
            if index==10:
                bad[-1]=h.digest(bad[10])
            with self.assertRaises(ValueError):
                m.score(*bad)

    def test_previously_frozen_predictions(self):
        out=h.read(m.PROTOCOL.with_name('memory-control-demo.json'))
        self.assertTrue(out['retrospective'])
        for mode in h.ENGINES:
            result=m.score(*frozen(mode))
            self.assertEqual(result,out['modes'][mode])
            self.assertEqual(result['assessment'],'synthetic')
            self.assertFalse(result['provenance_verified'])
            self.assertEqual(set(result['comparisons']),{'resolved','first','second'})
            self.assertEqual(result['comparisons']['resolved'],result['comparisons']['second'])
            # The panel gives both disputed actions zero probability.
            self.assertEqual(result['comparisons']['first']['personal']['reference'],.875)
            self.assertEqual(result['comparisons']['resolved']['personal']['reference'],
                             .625 if mode=='basic' else .875)
            self.assertEqual(result['comparisons']['resolved']['personal']['primary'],
                             1. if mode=='basic' else .75)
            self.assertNotIn('Сосед',str(result))

    def test_operator_and_custodian_folders(self):
        for mode in h.ENGINES:
            data,labels,docs,design,nonce,receipt,plan,registration,record,key,proof,memory=frozen(mode)
            public=h.receipt(data,labels,docs,design,nonce)
            with tempfile.TemporaryDirectory() as root:
                c,p=Path(root)/'sealed',Path(root)/'operator'
                c.mkdir()
                p.mkdir()
                for path in [c,p]:
                    for name,v in [('input',data),('plan',plan),('receipt',public)]:
                        h.write(path/(name+'.json'),v)
                args=['--receipt',receipt,'--registration',registration]
                with patch('sys.argv',['run','lock',str(p),*args]):
                    self.assertEqual(m.main(),memory)
                    self.assertEqual(h.read(p/'memory-lock.json'),proof)
                    with self.assertRaises(FileExistsError):
                        m.main()
                    h.write(p/'forecast.json',record)
                    with self.assertRaises(ValueError):
                        m.main()
                for name in docs:
                    (c/(name+'.txt')).write_text('synthetic '+name)
                for name,v in [('labels',labels),('design',design),('private',dict(nonce=nonce)),
                               ('memory-lock',proof),('forecast',record)]:
                    h.write(c/(name+'.json'),v)
                with patch('sys.argv',['run','score',str(c),*args,'--memory',memory,'--key',key]):
                    self.assertEqual(m.main(),h.digest(m.score(*frozen(mode))))
