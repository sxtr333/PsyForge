import unittest
from datetime import datetime,timedelta
from collections import Counter
from tools import studio_transfer as t, studio_transfer_verify as audit


def events():
    user='1'
    d=datetime(2009,1,1)
    for i in range(3):
        yield user,'a',d+timedelta(days=i),i%2
    d=datetime(2010,1,2)
    for i in range(5):
        yield str(3*(i+1)) if i<3 else 'f' if i==3 else '12','b',d+timedelta(minutes=i),int(i==0)
    yield user,'b',d+timedelta(minutes=3),1


class Transfer(unittest.TestCase):
    def test_blind_history(self):
        rows=list(events())
        xs,ys=t.build(reversed(rows),set(),Counter())
        self.assertEqual(xs,[dict(personal=1/3,last=0,recent=.5,count=3,social=1/3,volume=t.log1p(3))])
        changed=t.build(rows[:-2]+[(*rows[-1][:-1],0)],set(),Counter())
        self.assertEqual(xs,changed[0])
        self.assertNotEqual(ys,changed[1])
        self.assertFalse(t.build(rows,{'1'},Counter())[0])
        self.assertFalse(t.build(rows+[rows[-1]],set(),Counter())[0])

    def test_clock(self):
        rows=list(events())
        u,c,stamp,y=rows.pop()
        self.assertFalse(t.build(rows+[(u,c,stamp+timedelta(days=7),y)],set(),Counter())[0])
        self.assertFalse(t.build(rows+[(u,c,stamp-timedelta(minutes=1),y)],set(),Counter())[0])

    def test_exclusion(self):
        keys=set()
        seen=t.prior([b'V\t1\t12\tt\tEXAMPLE_Name',b'U\t12\tEXAM\xc3X'],keys)
        self.assertIn(t.name(b'example name'),seen)
        self.assertEqual(keys,{'exam'})
        case=[b'SRC:EXAM_NEW',b'TGT:A',b'YEA:2011',b'VOT:0',b'DAT:12:34, 22 January 2011']
        self.assertEqual(len(list(t.records(case,seen,Counter(),keys))),1)
        self.assertIn(t.name(b'Exam new'),seen)

    def test_frozen(self):
        report=t.read(t.DOCS/'transfer.json',audit.REPORT)
        self.assertEqual(report['version'],t.version())
        self.assertEqual(report['forecast'],audit.FORECAST)
        self.assertEqual(report['receipt'],audit.LOCK)
        self.assertEqual(sum(s['n'] for s in report['years'].values()),301)
        self.assertTrue(report['advantage'])
        self.assertLess(report['comparisons']['history']['candidate']['interval'][1],0)
        self.assertGreater(report['comparisons']['context']['candidate']['interval'][1],0)
