from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_goods as g, studio_goods_inputs as src, studio_goods_verify as check
from tools.studio_holdout import read


class PublicGoods(TestCase):
    def test_only_history(self):
        history=[[a,[4,6,8],0] for a in [10,13,15,15,10,7]]
        x,y,q=g.encode_history(history,2)
        self.assertEqual(y,(2,2,1,0,0))
        self.assertEqual(len(x),6)
        self.assertIn('relative=above',x[-1])
        with self.assertRaises(ValueError):
            src.request(history+[[15,[1,2,3],0]])
        with self.assertRaises(ValueError):
            src.request(history[:-1]+[[7,[1,3,4],'person']])
        self.assertEqual(src.request(history)['prompt'],src.encode(history).decode())

    def test_transfer_hides_unobserved(self):
        x,y,_=g.encode_history([[6,24]]*6,0,external=True)
        self.assertEqual(x[0],frozenset(['edge=inside','own=1','peers=1','relative=equal']))
        self.assertEqual(y,(1,)*5)
        self.assertNotEqual(x[0],g.event(6,18,0,0))

    def test_adversarial_forecast(self):
        y=[0,1,2,2]
        groups=[1,1,2,2]
        pred=dict(full=[[.5,.5,0],[.1,.6,.3],[0,0,1],[.5,.2,.3]],old=[[0,1,0]]*4)
        report,_=g.evaluate(pred,[dict(y=v,group=u) for v,u in zip(y,groups)],'full','old')
        self.assertTrue(check.scores(y,groups,pred,report)['verified'])
        report['models']['full']['matrix'][1][1]+=1
        with self.assertRaises(ValueError):
            check.scores(y,groups,pred,report)

    def test_frozen(self):
        version=g.version()
        for name,primary,base,expected in [('goods','full','old',688),('dpg','without_qwen','personal',180)]:
            r=read(g.DOCS/(name+'.json'))
            self.assertEqual(r['version'],version)
            self.assertEqual(r['n'],expected)
            c=r['comparisons'][base]
            self.assertEqual(r['advantage'],max(c['interval']+c['leave_one_out'])<0)
            self.assertAlmostEqual(r['models'][primary]['brier']-r['models'][base]['brier'],c['delta'])
        self.assertEqual(read(g.DOCS/'goods.json')['forecast'],check.FORECAST)
        self.assertEqual(read(g.DOCS/'dpg.json')['forecast'],check.DPG_FORECAST)

    def test_receipt(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            (root/'receipt').write_bytes(b'{}')
            with self.assertRaises(ValueError):
                g.training(root)
