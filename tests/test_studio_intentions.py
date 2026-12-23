import unittest
from copy import deepcopy
from unittest.mock import patch
from tools import studio_intentions as s, studio_intention_review as review


class Intentions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=s.inputs()

    def test_exact_context_and_separated_roles(self):
        self.assertEqual(len(self.rows),57)
        self.assertEqual(s.stamp(self.rows)['inputs'],'896cd1f570a9196f294a3af5d6cb372e68a9f3d8c996de25986c6411a2e4bea3')
        self.assertEqual(review.baseline(self.rows),{k:dict(absent=55,unsure=2) for k in 'ab'})
        for row in self.rows:
            orig=deepcopy(row['original'])
            b=s.changed(row,'B')
            c=s.changed(row,'C')
            self.assertEqual(c,b|dict(task=s.SHORT))
            self.assertIn(s.INTENTIONS[row['tech']][1],b['task'])
            self.assertNotIn(s.INTENTIONS[row['tech']][1],c['task'])
            self.assertNotEqual(b['view']['разговор'][-1][1],orig['view']['разговор'][-1][1])
            self.assertEqual(b['view']['разговор'][-1][0],orig['view']['разговор'][-1][0])
            b['view']['разговор'][-1]=orig['view']['разговор'][-1]
            self.assertEqual(b,orig)
            self.assertEqual(row['original'],orig)
            self.assertEqual(s.changed(row|dict(line='Будущий исход',code=1),'C'),c)

    def test_no_override_of_refusal(self):
        for tech,(_,text) in enumerate(s.INTENTIONS):
            self.assertEqual(s.mark(tech,False,text,1),'stop')
            self.assertEqual(s.mark(tech,False,'Давайте прервём встречу. '+text,0),'stop')
            self.assertEqual(s.mark(tech,False,text,2),'doubt')
            self.assertEqual(s.mark(tech,False,'Пока не готов.',0),'other')

    @patch.object(s.actors,'request',side_effect=AssertionError('offline replay'))
    def test_blind_readings_and_frozen_questions(self,_request):
        from tools import studio_intention_echo as e
        report,pairs=review.audit(e.FIXED)
        self.assertEqual(len(pairs),57)
        self.assertEqual(report,review.load('intentions-review'))
        source=review.JS.read_text()
        self.assertEqual(review.generated(source,report,pairs),source)
        self.assertEqual([report['groups'][a]['both_plan'] for a in 'ABC'],[0,4,0])
        self.assertEqual(report['groups']['B']['both_plan_rule_no'],2)
        bad=review.load('intentions-fixed')
        next(iter(bad['answers'].values()))['C']['line']='После опыта'
        with self.assertRaises(ValueError):
            s.verify(bad,e.FIXED)

    @patch.object(s.actors,'request',side_effect=AssertionError('offline replay'))
    def test_only_memory_channel_changes(self,_request):
        from tools import studio_intention_echo as e, studio_echo_review as audit
        data=review.load('intention-echo-fixed')
        rows=e.verify(data,audit.KEY)
        self.assertEqual([row['episode'] for row in rows],[5,17])
        for row in rows:
            for i in range(5):
                a,b,c,d=[e.variant(row,k,i) for k in 'ABCD']
                self.assertEqual(a['seed'],row['request']['seed']+10007*i)
                self.assertEqual(c['view'].pop(e.PLAN_FIELD),[row['plan']['line']])
                self.assertEqual(b['view'].pop(e.PLAN_FIELD),[])
                self.assertEqual(c,b)
                a['view'][e.ECHO].pop()
                if not a['view'][e.ECHO]:
                    a['view'].pop(e.ECHO)
                a['view'][e.PLAN_FIELD]=[row['plan']['line']]
                self.assertEqual(a,d)
        data['results'][0]['answers']['B']['line']='Подмена'
        with self.assertRaises(ValueError):
            e.verify(data,audit.KEY)

    @patch.object(s.actors,'request',side_effect=AssertionError('offline replay'))
    def test_echo_audit_matches_published_pairs(self,_request):
        from tools import studio_echo_review as audit
        report,groups=audit.audit()
        self.assertEqual(report,review.load('intention-echo-review'))
        self.assertEqual(report['BC'],dict(n=10,changed_code=5,changed_line=10,decisive_pairs=10,lost=2,gained=0))
        self.assertEqual(sum(r['code_and_both_other'] for r in report['groups'].values()),18)
        source=review.JS.read_text()
        self.assertEqual(audit.generated(source,groups),source)
        with patch.object(audit,'load',lambda name:{} if name.endswith('-a') else review.load(name)):
            with self.assertRaises(ValueError):
                audit.audit()
