from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from tools import studio_adaptive as a, studio_holdout as h, studio_pool as pool
from tests.test_studio_holdout import fixture


class Pool(TestCase):
    def example(self,q=1):
        return pool.sample([frozenset([k]) for k in 'abb'],[0,1],q,3)

    def test_convex_optimum(self):
        opposite=dict(a=[1.,0.],b=[0.,1.])
        w=pool.weights([opposite,opposite],[0,1],('a','b'))
        self.assertAlmostEqual(w['a'],.5)
        w=pool.weights([opposite]*3,[1,1,0],('a','b'))
        self.assertAlmostEqual(w['a'],(1/3+.0005)/1.001)
        self.assertAlmostEqual(sum(w.values()),1.)
        bad=dict(a=[0.,1.,0.],b=[.9,.1,0.],c=[0.,0.,1.])
        self.assertEqual(pool.weights([bad],[0],tuple(bad)),dict(a=0,b=1,c=0))

    def test_held_out_group(self):
        rows=[(self.example(),i%3) for i in range(6)]
        groups=[0,0,1,1,2,2]
        preds=pool.oof(rows,groups,3)
        rows[0]=self.example(),2
        rows[1]=self.example(),0
        self.assertEqual(preds[:2],pool.oof(rows,groups,3)[:2])
        self.assertEqual(preds[0]['base'],[.25,.25,.5])
        with self.assertRaises(ValueError):
            pool.oof(rows,[1]*6,3)

    def test_ablations(self):
        rows=[(self.example(),i%3) for i in range(6)]
        fitted=pool.fit(rows,[0,0,1,1,2,2],3)
        p=pool.predict(rows,[self.example(1),self.example(2)],3,fitted)
        for method in ('history_only','context_only','without_qwen'):
            self.assertEqual(p[method][0],p[method][1])
        self.assertNotEqual(p['old'][0],p['old'][1])
        for group in p.values():
            for row in group:
                self.assertAlmostEqual(sum(row),1)
                self.assertGreaterEqual(min(row),0)

    def test_invalid_codes(self):
        for code in (3,-1,True):
            with self.assertRaises(ValueError):
                self.example(code)


class Adaptive(TestCase):
    def api(self,path,payload=None):
        if path=='tags':
            return dict(models=[dict(name=m,digest='version') for m in h.panel.MODELS])
        if path=='version':
            return dict(version='test')
        return dict(model=payload['model'],done=True,done_reason='stop',prompt_eval_count=30,response='{"code":1}')

    def test_training_blind(self):
        for mode in ('basic','panel'):
            row=fixture(mode)[0]['development'][0]
            before=a.request(row,mode)
            changed=dict(row,id='X',family='Y',subject='Z',action='Другое')
            self.assertEqual(before,a.request(changed,mode))
            changed['event']='Заменена ситуация'
            self.assertNotEqual(before,a.request(changed,mode))

    def test_custody(self):
        for mode in ('basic','panel'):
            files=fixture(mode)
            data=files[0]
            public=h.receipt(*files)
            receipt=h.digest(public)
            plan=h.register(data,public,receipt,self.api)
            reg=h.digest(plan)
            args=(data,public,receipt,plan,reg)
            proof=a.fit(*args,self.api)
            lock=h.digest(proof)
            record=h.predict(*args,self.api)
            key=h.digest(record)
            extra=a.predict(*args,proof,lock,record,key)
            seal=h.digest(extra)
            score_args=(*files,receipt,plan,reg,record,key,proof,lock)
            result=a.score(*score_args,extra,seal)
            self.assertEqual(result['assessment'],'synthetic')
            self.assertFalse(result['provenance_verified'])
            self.assertEqual(len(result['models']['full']['matrix']),10)
            self.assertAlmostEqual(result['models']['old']['brier'],result['comparisons']['old']['reference'])
            self.assertNotIn('Ситуация',str(result))
            fake=deepcopy(extra)
            fake['predictions']['full'][0][0]+=.01
            for checksum in (seal,h.digest(fake)):
                with self.assertRaises(ValueError):
                    a.score(*score_args,fake,checksum)
            proof['weights']['full']['qwen']+=.05
            with self.assertRaises(ValueError):
                a.predict(*args,proof,h.digest(proof),record,key)

    def test_published_demo(self):
        demo=h.read(Path('docs/studio/v7/adaptive-demo.json'))
        self.assertEqual(demo['assessment'],'synthetic')
        self.assertEqual(demo['n'],2)
        self.assertEqual(set(demo['actions']),set(h.ACTIONS))

    def test_operator_folder_rejects_forms(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('input.json','receipt.json','plan.json'):
                (root/name).touch()
            a.operator_folder(root,'fit')
            (root/'adaptive-lock.json').touch()
            a.operator_folder(root,'generate')
            (root/'forecast.json').touch()
            a.operator_folder(root,'predict')
            (root/'first.html').touch()
            with self.assertRaises(ValueError):
                a.operator_folder(root,'predict')

    def test_incomplete_panel_before_unlock(self):
        files=fixture('panel')
        public=h.receipt(*files)
        receipt=h.digest(public)
        plan=h.register(files[0],public,receipt,self.api)
        args=(files[0],public,receipt,plan,h.digest(plan))
        proof=a.fit(*args,self.api)
        record=h.predict(*args,self.api)
        branches=record['forecast']['results']
        name=next(k for k in branches if k!=plan['model_plan']['primary'])
        branches[name]['2']=True
        with self.assertRaises(ValueError):
            a.predict(*args,proof,h.digest(proof),record,h.digest(record))
        del branches[name]
        with self.assertRaises(ValueError):
            a.predict(*args,proof,h.digest(proof),record,h.digest(record))

    def test_changes_at_each_operator_stage(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools import studio_swap as swap

        with TemporaryDirectory() as d:
            p=Path(d)
            files=fixture('basic')
            h.write(p/'input.json',files[0])
            key=h.write(p/'receipt.json',h.receipt(*files))
            reg=h.operator(p,'register',key,api=self.api)
            opts=['--receipt',key,'--registration',reg]
            for mod,stage,fn,output,flag in [
                (a,'fit','fit','adaptive-lock','--lock'),
                (a,'generate','lock','forecast','--key'),
                (a,'predict','predict','adaptive-forecast','--seal'),
                (swap,'lock','lock','swap-lock','--swap')]:
                original=getattr(mod,fn)
                def modified(*args):
                    result=original(*args)
                    with (p/'input.json').open('ab') as f:
                        f.write(b' ')
                    return result
                with self.subTest(stage=stage),patch('sys.argv',['run',stage,d,*opts]),patch.object(h.basic,'local',self.api):
                    with patch.object(mod,fn,modified),self.assertRaises(ValueError):
                        mod.main()
                    self.assertFalse((p/(output+'.json')).exists())
                    (p/'input.json').write_bytes(h.encode(files[0]))
                    digest=mod.main()
                    self.assertEqual(digest,h.digest(h.read(p/(output+'.json'))))
                    opts.extend([flag,digest])
