from copy import deepcopy
from importlib.util import find_spec
from unittest import TestCase, skipUnless
from tools import studio_helping as h
from tools import studio_helping_inputs as src


def records():
    return [dict(id=str(u), counter=i, day=(i-1)//5+1, beep=(i-1)%5+1,
                 ema_time=i, helping_binary=str((u+i)%2), social_binary=1, freetime=0,
                 **{k:25 for k in src.MOOD})
            for u in range(12) for i in range(1,36)]


class Helping(TestCase):
    def test_hidden(self):
        rows=records()
        train, x, y, counts=src.split(rows)
        self.assertEqual(counts,dict(total=12,training=6,test=6,excluded={}))
        for row in rows:
            if row['counter']>=34:
                row.update(helping_binary=str(1-int(row['helping_binary'])),social_binary=0,
                           freetime=1,**{k:99 for k in src.MOOD})
        _, changed, outcome, _=src.split(reversed(rows))
        self.assertEqual(x,changed)
        self.assertTrue(all(old['y']!=new['y'] for old,new in zip(y,outcome)))
        for item in x:
            self.assertEqual(item['count'],33)
            self.assertEqual(item['stressed'],25)
            self.assertEqual(set(item),set(src.PAST+src.MOOD+src.CONTEXT))
            with self.assertRaises(ValueError):
                src.valid(dict(item,answer=0))

    def test_missing(self):
        rows=records()
        rows[32]['helping_binary']='NA'
        rows[35+33]['ema_time']=32
        rows[70+32]['stressed']='NA'
        self.assertEqual(src.split(rows)[3]['excluded'],dict(response=1,order=1,prior_or_state=1))
        with self.assertRaises(ValueError):
            src.split(rows+[deepcopy(rows[-1])])
        with self.assertRaises(ValueError):
            src.features({34:rows[33]})

    @skipUnless(find_spec('numpy'),'Fitting requires NumPy')
    def test_penalty(self):
        rows=[({'x':x,'constant':1},x) for x in [0,1]*12]
        m=h.fit(rows,['x','constant'])
        self.assertEqual(m['coefficients']['constant'],0)
        low,high=[h.predict(m,r) for r,_ in rows[:2]]
        self.assertAlmostEqual(low+high,1)
        self.assertTrue(0<low<.5<high<1)
        self.assertAlmostEqual(24*(high-1)+10*m['coefficients']['x']/2,0)
