from contextlib import closing
from copy import deepcopy
import json
import unittest
from tools import studio_curves as c


class Curves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=json.loads((c.DOCS/'curves.json').read_bytes())
        key=next(k for k,v in cls.report.items() if v['first']==73101)
        with closing(c.studies.open_study(c.ROOT/'runs/studio/series',key)) as db:
            cls.record=json.loads(c.studies.recording(db,'validation',73101))

    def test_archive(self):
        self.assertEqual(len(self.report),7)
        self.assertEqual(sum(r['events'] for r in self.report.values()),150888)
        for key,row in self.report.items():
            self.assertEqual(row['neutral'],row['starts'])
            with closing(c.studies.open_study(c.ROOT/'runs/studio/series',key)) as db:
                records=[]
                for seed in range(row['first'],row['last']+1):
                    r=json.loads(c.studies.recording(db,'validation',seed))
                    records.append(c.visits(r))
                self.assertEqual(c.paired(records),row['summary'])

    def test_first_and_last(self):
        points=c.visits(self.record)['points']
        self.assertEqual([p['episode'] for p in points],[None,1,2,3])
        self.assertEqual(points[0]['control'],self.record['branches'][7]['episodes'][0]['before']['stress'])
        self.assertEqual(points[-1]['label'],'После')

    def test_reject_partial_or_unpaired(self):
        r=deepcopy(self.record)
        r['branches'][1]['episodes'][0]['frames']=[]
        with self.assertRaises(ValueError):
            c.visits(r)
        a=c.visits(self.record)
        with self.assertRaises(ValueError):
            c.paired([a,a])
        b=deepcopy(a)
        b['seed']+=1
        b['points'][1]['episode']+=1
        with self.assertRaises(ValueError):
            c.paired([a,b])

    def test_no_inference(self):
        self.assertEqual(c.reproduce(self.record),dict(unique=217,reused=240,created=0))
        changed=deepcopy(self.record)
        changed['branches'][0]['episodes'][1]['after']['stress']+=1
        with self.assertRaises(ValueError):
            c.reproduce(changed)

    def test_long_archive(self):
        report=json.loads((c.DOCS/'long-course.json').read_bytes())
        raw=(c.ROOT/'runs/studio'/(report['record']+'.json')).read_bytes()
        self.assertEqual(c.sha256(raw).hexdigest(),report['sha256'])
        record=json.loads(raw)
        c.studies.verify_run(record)
        self.assertEqual(c.reproduce(record),report['replay'])
        self.assertEqual(c.paired([c.visits(record)]),report['summary'])
        groups=[b['episodes'] for b in record['branches']]
        for i,es in enumerate(groups):
            meetings=list(c.course_audit.check_course(es))
            self.assertEqual(len(meetings),8 if i<7 else 0)
            self.assertEqual(sum(e['session']['outcome'].startswith('Остановка') for e in es),
                             report['branches'][i]['stops'])
            self.assertEqual(sum(bool(e['session']['skill']) for e in es),0)
