from pathlib import Path
from unittest import TestCase

from tools import studio_swap as s, studio_pool as pool, studio_adaptive as a, studio_holdout as h
from tests.test_studio_holdout import fixture


class Swaps(TestCase):
    def example(self,action,length=2):
        return pool.sample([frozenset('z')]*(length+1),[action]*length,8,s.K)

    def test_mean_of_losses_excludes_self_and_other_lengths(self):
        cases=[self.example(i,3 if i==3 else 2) for i in range(4)]
        w={name:float(name=='personal') for name in pool.ARMS['without_qwen']}
        pred=[pool.point(s.K,i) for i in range(4)]
        rows=s.alternatives([(cases[0],0)],cases,w,pred)
        self.assertIsNone(rows[3])
        self.assertEqual(rows[0]['loss'][:4],[2,1,1,2])
        self.assertTrue(rows[0]['changed'])
        self.assertEqual(rows[0]['n'],2)
        methods=dict(without_qwen=pred,context_only=pred)
        self.assertEqual(s.summarize(rows,methods,[0,1,2,3])['delta'],-2)
        self.assertEqual(s.summarize(rows,methods,[1,2,0,3])['delta'],1)
        self.assertIsNone(s.summarize([None]*4,methods,[0,1,2,3]))
        with self.assertRaises(ValueError):
            s.alternatives([(cases[0],0)],cases,w,pred[::-1])

    def test_recipient_situation_unchanged(self):
        cases=[pool.sample([frozenset(k)]*3,[i,i],i,s.K) for i,k in enumerate('ab')]
        train=list(zip(cases,[0,1]))
        w={name:float(name=='context') for name in pool.ARMS['without_qwen']}
        pred=[p['context'] for p in pool.experts(train,cases,s.K)]
        self.assertNotEqual(*pred)
        self.assertFalse(any(d['changed'] for d in s.alternatives(train,cases,w,pred)))
        with self.assertRaises(ValueError):
            s.alternatives(train,cases,dict(w,qwen=0.),pred)

    def test_locked_basic_and_panel(self):
        def api(path,payload=None):
            if path=='tags':
                return dict(models=[dict(name=m,digest=m) for m in h.panel.MODELS])
            if path=='version':
                return dict(version='test')
            return dict(model=payload['model'],done=True,done_reason='stop',prompt_eval_count=8,response='{"code":1}')
        for mode in ('basic','panel'):
            files=fixture(mode)
            data=files[0]
            public=h.receipt(*files)
            stamp=h.digest(public)
            plan=h.register(data,public,stamp,api)
            args=(data,public,stamp,plan,h.digest(plan))
            proof=a.fit(*args,api)
            forecast=h.predict(*args,api)
            args+=proof,h.digest(proof),forecast,h.digest(forecast)
            extra=a.predict(*args)
            args+=extra,h.digest(extra)
            lock=s.lock(*args)
            checksum=h.digest(lock)
            value=s.score(files,*args[1:],lock,checksum)
            self.assertEqual(value['assessment'],'synthetic')
            self.assertFalse(value['provenance_verified'])
            self.assertEqual(value['eligible']+value['excluded'],2)
            lock['rows']=[]
            with self.assertRaises(ValueError):
                s.score(files,*args[1:],lock,h.digest(lock))

    def test_demo(self):
        demo=h.read(Path('docs/studio/v7/swap-demo.json'))
        self.assertEqual(demo['assessment'],'synthetic')
        self.assertEqual(demo['eligible'],8)
        self.assertEqual(demo['swaps'],56)
