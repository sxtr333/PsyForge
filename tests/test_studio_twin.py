import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import studio_twin as t


class TwinTest(unittest.TestCase):
    def test_published_receipt_and_ui(self):
        raw=(t.DOCS/'twin.json').read_bytes()
        self.assertEqual(t.digest(raw),'0932490ce7fb39163d614b857b36f09212c817073d66ba14ed885946fec27a29')
        report=json.loads(raw)
        self.assertEqual(t.digest(t.encode(report['receipt'])),report['key'])
        self.assertEqual(report['key'],'bcbbc495f694666a02469862b1bae4301d233d0372c140960b33c8d97007bb9c')
        self.assertEqual(report['receipt']['program'],t.digest(Path(t.__file__).read_bytes()))
        self.assertEqual(report['receipt']['plan'],t.digest((t.DOCS/'twin-plan.md').read_bytes()))
        self.assertEqual(report['receipt']['files'],t.FILES)
        self.assertEqual(report['receipt']['test'],sum(report['sizes'].values()))
        self.assertEqual(report['receipt']['unchanged'],0)
        js=t.DOCS.parents[2]/'psyforge/studio/static/research.js'
        self.assertIn('const twinData='+raw.decode()+'\n',js.read_text())
        for key,c in report['comparisons'].items():
            m,n=key.split('-')
            self.assertAlmostEqual(c['mean'],report['brier'][m]-report['brier'][n])
            self.assertEqual(c['improved']+c['worse']+c['equal'],1029)
            self.assertEqual(c['passes'],key!='emotion-memory')
        self.assertNotIn('"pid"',raw.decode())

    def test_disjoint_people_and_fixed_order(self):
        ids=list(map(str,range(2058)))
        a,b=t.parts(ids)
        self.assertEqual((a,b),t.parts(ids[::-1]))
        self.assertEqual(len(set(a)&set(b)),0)
        with self.assertRaises(ValueError):
            t.parts(ids[:-1]+['0'])

    def test_hidden_values_excluded_and_multiple_variants_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'data.csv'
            q={i:{'Options':list('abcdefg')} for i in t.ITEMS}
            past={k:('QID161',5,()) for k in ('a','b')}
            for value in ('a','g','not a rating'):
                f.write_text('pid,QID161,QID162\na,e,\nb,'+value+',\n')
                self.assertEqual(t.read(f,q,past,{'a'}),{'a':1})
            for value in ('b,a,d','b,,d','b,,','a,e,','c,a,'):
                f.write_text('pid,QID161,QID162\na,e,\n'+value+'\n')
                with self.assertRaises(ValueError):
                    t.read(f,q,past,{'a'})

    def test_no_outcome_access_on_receipt_mismatch(self):
        with patch.object(t,'read',side_effect=AssertionError):
            with self.assertRaises(ValueError):
                t.score(({},None,None,None,None,None),'spoof')

    def test_fixed_model_with_manual_solution_and_missing_cell(self):
        data={k:('v',5,(x,)) for k,x in zip('abcde',[1,3,1,3,3])}
        data['e']=('v',2,(3,))
        pred,same=t.forecasts(data,['a','b'],['c','d','e'],{'a':0,'b':1})
        self.assertEqual(same,1)
        self.assertEqual(pred[0][:3],(.5,1,.5))
        self.assertEqual(pred[2][:3],(.5,0,.5))
        self.assertAlmostEqual(pred[0][3],.5-1/102)
        self.assertAlmostEqual(pred[0][4],.5+1/102)
        self.assertEqual(pred[1][3],pred[0][4])
        self.assertEqual(pred[2][3],pred[2][4])
        with self.assertRaises(ValueError):
            t.forecasts(data,['a','b'],['c','d','e'],{'a':0,'b':1,'c':1})

    def test_no_success_with_opposite_subgroups(self):
        ind=['QID161']*19+['QID162']
        result=t.contrast([-.3]*19+[.01],ind)
        self.assertLess(result['interval'][1],0)
        self.assertFalse(result['passes'])
        self.assertTrue(t.contrast([-.3]*20,ind)['passes'])
