from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_recal_inputs as src, studio_recal as cal


def sample():
    return [dict(id=uid,counter=i,day=1+(i-1)//5,beep=1+(i-1)%5,ema_time=8+2*((i-1)%5),
                 helping_binary=str(i%2),social_binary=0,freetime=1,
                 **{k:i for k in src.src.MOOD})
            for uid,end in [('train',35),('test',32)] for i in range(1,end+1)]


class Calibration(TestCase):
    def test_no_future_values(self):
        rows=sample()
        xs,train,test=src.partition(rows)
        self.assertEqual(len(xs),2)
        self.assertEqual((len(train),len(test)),(1,1))
        for item in xs:
            n=5*int(item['day'])-2
            self.assertEqual(item['x']['count'],n)
            self.assertEqual(item['x']['stressed'],n)
            self.assertAlmostEqual(item['x']['personal'],.5)
            self.assertAlmostEqual(item['x']['same_slot'],(int(item['day'])//2)/(int(item['day'])+1))
            self.assertEqual(item['x']['last'],0)
            self.assertAlmostEqual(item['x']['recent'],1/3)
        for row in rows:
            if row['counter']>=(19 if row['id']=='train' else 29):
                row.update(helping_binary='0',stressed=98,energy_mood=87,freetime=0,social_binary=1)
        changed,dev,held=src.partition(reversed(rows))
        self.assertEqual(changed,xs)
        self.assertNotEqual(train,dev)
        self.assertNotEqual(test,held)

    def test_missing_and_order(self):
        rows=sample()
        rows[18]['helping_binary']='NA'
        self.assertEqual(len(src.partition(rows)[0]),1)
        rows[-4]['ema_time']=1
        with self.assertRaises(ValueError):
            src.partition(rows)
        with self.assertRaises(ValueError):
            src.partition(sample()+sample())

    def test_model_sees_history_only_and_can_resume(self):
        items,_,_=src.partition(sample())
        calls=[]
        def api(path,body=None):
            if path=='tags':
                return dict(models=[dict(name=src.llm.MODEL,digest=src.MODEL)])
            if path=='version':
                return dict(version='test')
            calls.append(body['prompt'])
            return dict(done=True,done_reason='stop',model=src.llm.MODEL,
                        response='{"percent":43}',prompt_eval_count=150)
        with TemporaryDirectory() as d:
            root=Path(d)
            key=src.save(root/'receipt',dict(protocol=src.version(),inputs=src.save(root/'inputs',items)))
            result=src.read(root/'qwen',src.infer(root,key,api))
            self.assertEqual([p['p'] for p in result['predictions']],[.43,.43])
            (root/'qwen').unlink()
            self.assertEqual(src.read(root/'qwen',src.infer(root,key,api)),result)
            self.assertEqual(len(calls),2)
            for item,call in zip(items,calls):
                self.assertEqual(call,src.TASKS[item['day']]+src.encode(item['x']).decode())
                self.assertIn('day '+item['day']+'.',call)

    def test_primary_is_raw_and_secondary_is_history(self):
        ps=[dict(last=0,learned=.1,history=.2,combined=.3,personal=.05,qwen=.8) for _ in range(12)]
        r=cal.evaluate(ps,[0]*12)
        self.assertEqual(r['primary'],'qwen')
        self.assertTrue(r['advantage'])
        self.assertAlmostEqual(r['combined_vs_history']['delta'],.05)
        self.assertAlmostEqual(r['comparisons']['qwen']['person']['delta'],-.63)
