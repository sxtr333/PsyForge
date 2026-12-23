from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import studio_holdout as h
from tests.test_studio_person_panel import decisions,example
from tests.test_studio_trajectories import sample


def fixture(mode):
    data=(example if mode=='panel' else sample)()
    docs={k:h.sha(('synthetic '+k).encode()) for k in h.DOCS}
    data.update({k:v for k,v in docs.items() if k!='protocol'})
    design=dict(mode=mode,synthetic=True,development=2,test=2)
    return data,decisions(),docs,design,'7'*64


class Holdout(unittest.TestCase):
    def setUp(self):
        self.payloads=[]

    def api(self,path,payload=None):
        if path=='tags':
            return dict(models=[dict(name=m,digest=m) for m in h.panel.MODELS])
        if path=='version':
            return dict(version='local')
        self.assertEqual(path,'generate')
        self.payloads.append(h.encode(payload))
        return dict(done=True,done_reason='stop',prompt_eval_count=50,model=payload['model'],response='{"code":1}')

    def run_blind(self,args):
        data=args[0]
        public=h.receipt(*args)
        checksum=h.digest(public)
        self.assertFalse(set(public)&{'labels','nonce','raters'})
        self.assertNotIn(args[-1],str(public))
        plan=h.register(data,public,checksum,self.api)
        registration=h.digest(plan)
        result=h.predict(data,public,checksum,plan,registration,self.api)
        return [*args,checksum,plan,registration,result,h.digest(result)]

    def test_same_prompt_when_labels_and_key_order_change(self):
        for mode in ('basic','panel'):
            self.payloads=[]
            args=fixture(mode)
            sealed=self.run_blind(args)
            first=self.payloads
            self.assertEqual(len(first),20 if mode=='panel' else 2)
            changed=deepcopy(args)
            past=changed[0]['test'][0]['history']
            past[0]=dict(reversed(list(past[0].items())))
            changed[1]['adjudication']['actions']['3']='Уйти'
            self.payloads=[]
            other=self.run_blind(changed)
            self.assertNotEqual(sealed[5],other[5])
            self.assertEqual(first,self.payloads)
            self.assertEqual(sealed[8]['forecast'],other[8]['forecast'])
            report=h.score(*sealed)
            self.assertEqual(report['assessment'],'synthetic')
            self.assertIsNone(report['primary_beats_base'])
            self.assertFalse(report['provenance_verified'])
            self.assertNotIn('Сосед',str(report))
            self.assertNotEqual(report['labels_sensitivity']['first']['errors'],
                                report['labels_sensitivity']['second']['errors'])

    def test_change_after_sealing(self):
        sealed=self.run_blind(fixture('basic'))
        for index,change in [
                (0,lambda d:d['test'][0].update(event='Изменена ситуация')),
                (1,lambda d:d['adjudication']['actions'].update({'3':'Уйти'})),
                (1,lambda d:d['first'].update(rater='other')),
                (2,lambda d:d.update(protocol='9'*64)),
                (3,lambda d:d.update(synthetic=False)),
                (6,lambda d:d.update(rule='changed')),
                (8,lambda d:d['forecast']['predictions'].update({'3':5}))]:
            bad=deepcopy(sealed)
            change(bad[index])
            with self.assertRaises(ValueError):
                h.score(*bad)
        bad=deepcopy(sealed)
        bad[8]['forecast']['base'].reverse()
        bad[9]=h.digest(bad[8])
        with self.assertRaisesRegex(ValueError,'база'):
            h.score(*bad)
        with patch.object(h.basic,'ACTIONS',tuple(reversed(h.ACTIONS))):
            with self.assertRaises(ValueError):
                h.score(*sealed)

    def test_receipt_requires_complete_data(self):
        for index,change in [
                (0,lambda d:d['test'][0].update(family='G0')),
                (1,lambda d:d['first'].update(rater='B')),
                (1,lambda d:d['adjudication']['actions'].clear()),
                (2,lambda d:d.update(permission='9'*64)),
                (3,lambda d:d.update(test=99))]:
            bad=fixture('panel')
            change(bad[index])
            with self.assertRaises(ValueError):
                h.receipt(*bad)

    def test_numeric_result_does_not_confirm_sample(self):
        args=fixture('panel')
        args[3]['synthetic']=False
        args[1]['first']['actions']['2']=args[1]['second']['actions']['2']='Настаивать'
        report=h.score(*self.run_blind(args))
        self.assertTrue(report['numeric_criterion_met'])
        self.assertEqual(report['assessment'],'insufficient_outcome_variation')
        self.assertIsNone(report['result']['primary_beats_base'])

    def test_strict_files_and_responses(self):
        for raw in ('{"a":{"b":1,"b":2}}','{"x":NaN}'):
            with self.assertRaises(ValueError):
                h.parse(raw)
        for override in (dict(done=False),dict(response='{"code":4,"code":1}'),dict(response='{"code":true}')):
            response=self.api('generate',dict(model='x'))
            response.update(override)
            with self.assertRaises(ValueError):
                h.basic.answer(response,'x')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'out'
            h.write(path,{'a':1})
            self.assertEqual(path.stat().st_mode & 0o077,0)
            with self.assertRaises(FileExistsError):
                h.write(path,{'a':2})
            self.assertEqual(h.read(path),{'a':1})

    def test_published_synthetic_records_reproduce_offline(self):
        path=Path(__file__).resolve().parents[1]/'docs/studio/v7/holdout-demo.json'
        demo=h.read(path)
        self.assertTrue(demo['synthetic'])
        self.assertEqual(set(demo['modes']),set(h.ENGINES))
        for mode,artifact in demo['modes'].items():
            data,labels,docs,design,_=fixture(mode)
            result=h.score(data,labels,docs,design,artifact['nonce'],artifact['receipt'],
                           artifact['plan'],artifact['registration'],artifact['record'],artifact['key'])
            self.assertEqual(result,artifact['score'])
