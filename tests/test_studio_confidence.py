from unittest import TestCase
from tools import studio_confidence as c
from tempfile import TemporaryDirectory
from pathlib import Path
import json

class Confidence(TestCase):
    def setUp(self):
        self.rows={i:(1,2,1,1,3,0) for i in range(1,241)}

    def test_windows(self):
        x,y,_=c.summarize_block(self.rows,1)
        self.rows[21]=(1,6,2,0,1,1)
        self.rows[120]=(1,1,2,0,1,1)
        self.assertEqual((x,y,0),c.summarize_block(self.rows,1))
        self.rows[121]=(1,5,2,0,1,1)
        early,late,n=c.summarize_block(self.rows,1)
        self.assertEqual(x,early)
        self.assertAlmostEqual(late['y'],2+3/120)
        self.assertEqual(set(early),set(c.PAST+c.PARTNER))

    def test_missing(self):
        self.rows[1]=(1,0,1.5,0,6,1)
        x,y,n=c.summarize_block(self.rows,1)
        self.assertEqual((n,x['peer']),(1,3))
        self.rows[1]=(1,0,1,0,6,1)
        with self.assertRaises(ValueError):
            c.summarize_block(self.rows,1)
        del self.rows[1]
        with self.assertRaises(ValueError):
            c.summarize_block(self.rows,1)

    def test_balanced(self):
        rows=[dict(condition=i) for i in (4,1,3,2)]
        self.assertEqual(c.contrast(rows,[5,2,3,3]),1.5)
        with self.assertRaises(ValueError):
            c.contrast(rows[:3]+rows[:1],[5,2,3,3])

    def test_publish(self):
        r=json.loads((c.DOCS/'confidence.json').read_bytes())
        self.assertEqual(c.protocol(),r['protocol'])
        x=dict(own=3.5,accuracy=.75,peer=6,peer_accuracy=.75,order=2)
        self.assertEqual(round(c.predict(r['weights'],x)['full'],2),3.91)
        with self.assertRaises(ValueError):
            c.predict(r['weights'],dict(x,condition=4))
        with TemporaryDirectory() as d:
            (Path(d)/'receipt').write_text('{}')
            with self.assertRaises(ValueError):
                c.forecast(Path(d),r['receipt'])
