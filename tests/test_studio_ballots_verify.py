from datetime import datetime
from math import log1p
import unittest
from tools import studio_ballots_verify as audit


def events():
    panel=[x for x in range(100) if audit.role(x)==0]
    voter=next(x for x in range(100) if audit.role(x)==2)
    for day in range(1,9):
        yield voter,day,datetime(2006,2,day,12),100+day,int(day<=3)
    yield voter,8,datetime(2006,2,8,12),108,1
    for i,x in enumerate(panel[:5]):
        yield x,9,datetime(2007,1,1,i),109,int(i==0)
    yield panel[1],9,datetime(2007,1,1,1),109,1
    yield voter,9,datetime(2007,1,1,4),109,1
    yield voter,10,datetime(2007,2,1),110,0


class BallotVerification(unittest.TestCase):
    def test_time_order_ties_and_truncation(self):
        rows=list(events())
        expected=[(dict(personal=2/6,last=0,recent=0.,count=6,social=1/3,volume=log1p(3)),1,109)]
        self.assertEqual(audit.extract(reversed(rows)),([],expected))
        self.assertEqual(audit.extract(rows+[rows[-2]]),([],[]))

    def test_future_does_not_affect_features(self):
        rows=list(events())
        before=audit.extract(rows)[1]
        rows[-2]=(*rows[-2][:4],0)
        after=audit.extract(rows[:-1])[1]
        self.assertEqual(before[0][0],after[0][0])
        self.assertNotEqual(before[0][1],after[0][1])

    def test_filter(self):
        raw=[b'E\t0',b'U\t2\tC']
        raw.extend(f'V\t0\t{x}\t2006-10-23 01:02:00\tU'.encode() for x in [-1,2,0])
        cases=list(audit.parse(raw))
        self.assertEqual(len(cases),1)
        self.assertEqual(cases[0][-1],0)

    def test_crosscheck(self):
        labels=[]
        lines=[]
        for day,codes in enumerate([[1],[-1],[],[1,1]],1):
            labels.append((audit.match_key(b'X_Y',b'Z',datetime(2007,1,day,12,30,21)),1))
            for code in codes:
                lines.extend([b'SRC:X Y',b'TGT:Z',f'VOT:{code}'.encode(),f'DAT:12:30, {day} January 2007'.encode()])
        self.assertEqual(audit.secondary(lines,labels),dict(match=1,disagree=1,missing=1,ambiguous=1))

    def test_gradient(self):
        items=[({'x':1},0),({'x':1},1)]
        audit.check_fit(dict(bias=0,coefficients={'x':0}),{'x'},items)
        with self.assertRaises(ValueError):
            audit.check_fit(dict(bias=-.1,coefficients={'x':.1}),{'x'},items)
