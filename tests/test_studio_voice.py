from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_voice as v, studio_voice_verify as audit


class IndividualAdjustment(TestCase):
    def rows(self,target):
        for i,t in enumerate((datetime(2008,2,1),datetime(2008,2,2),v.CUT)):
            c=str(i)
            for j,u in enumerate(('3','6','9')):
                yield u,c,t+timedelta(minutes=j),int(j>0)
            yield '1',c,t+timedelta(minutes=3),target if i==2 else i
            yield 'c',c,t+timedelta(minutes=3),1
            yield 'f',c,t+timedelta(minutes=4),1

    def test_hidden_target_and_same_minute(self):
        rows=list(self.rows(1))
        xs,ys=v.partition(rows,set())
        hidden,other=v.partition(self.rows(0),set())
        self.assertEqual(xs,[dict(past=[[2,3,0],[2,3,1]],now=[2,3])])
        self.assertEqual(xs,hidden)
        self.assertEqual((ys[0]['y'],other[0]['y']),(1,0))
        self.assertEqual(v.partition(reversed(rows),set()),(xs,ys))
        self.assertEqual(v.partition(rows,{'1'}),([],[]))
        self.assertEqual(v.partition(rows+[rows[-3]],set()),([],[]))
        self.assertEqual(v.partition(rows+[rows[-4]],set()),([],[]))

    def test_one_per_day_and_seven_day_window(self):
        rows=list(self.rows(1))
        rows[6:12]=[(u,c,t-timedelta(days=1)+timedelta(hours=1),b) for u,c,t,b in rows[6:12]]
        self.assertEqual(v.partition(rows,set()),([],[]))
        rows=list(self.rows(1))
        rows.append(('12','2',v.CUT-timedelta(days=7),1))
        self.assertEqual(v.partition(rows,set()),([],[]))

    def test_prompt_whitelist(self):
        x=v.partition(self.rows(1),set())[0][0]
        v.valid(x)
        for bad in [dict(x,label=1),dict(x,now=[2,2]),dict(x,past=x['past']*4),
                    dict(x,now=[3,4,1]),dict(x,now=[True,4])]:
            with self.assertRaises(ValueError):
                v.valid(bad)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'outcomes').touch()
            with self.assertRaises(ValueError):
                v.predict(root,'x',lambda *args:self.fail('Should reject labels first'))

    def test_equation_and_reversal(self):
        ys=[1,1,0,1]
        self.assertAlmostEqual(v.offset([.75]*4,ys),0)
        self.assertGreater(v.offset([.5]*4,ys),0)
        self.assertLess(v.offset([.95]*4,ys),0)
        p=[.1,.25,.4,.9]
        b=v.offset(p,ys)
        self.assertAlmostEqual(sum(y-v.adjust(q,b) for y,q in zip(ys,p)),b)
        self.assertAlmostEqual(b,-v.offset([1-q for q in p],[1-y for y in ys]))

    def test_swap_excludes_self_and_unmatched(self):
        rows=[dict(length=n,offset=b,p=dict(context=.5,learned=v.adjust(.5,b)))
              for n,b in [(2,1.),(2,-1.),(3,0.)]]
        labels=[dict(y=y) for y in (1,0,1)]
        r=v.placebo(rows,labels)
        self.assertEqual(r['n'],2)
        self.assertLess(r['delta'],0)
        self.assertAlmostEqual(r['other'],v.adjust(.5,1)**2)
        self.assertIsNone(v.placebo(rows[1:],labels[1:]))

    def test_report(self):
        report=v.read(v.DOCS/'voice.json','77de2cbf7d0b46351586d789fcbc42923c72fe17d6a9b11fe6631c4a3c92e815')
        self.assertEqual(report['version'],v.version())
        self.assertEqual(report['forecast'],audit.FORECAST)
        self.assertEqual(report['primary'],'context')
        control=report['comparisons']['context']['candidate']
        self.assertEqual(report['advantage'],max(control['interval']+control['leave_one_out'])<0)
        self.assertEqual(report['fixed']-report['broken'],round(report['n']*(
            report['models']['learned']['accuracy']-report['models']['context']['accuracy'])))
