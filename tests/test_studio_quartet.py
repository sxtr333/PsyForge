from io import BytesIO
from pathlib import Path
from itertools import product
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_quartet as q, studio_second_review as second
from tests.test_studio_raters import r, h, demo, fixture, form, mark


class Quartet(TestCase):
    def test_all_votes(self):
        out=q.audit([list(product([False,True],repeat=4))])
        self.assertEqual(out['votes'],[1,4,6,4,1])
        self.assertEqual(out['rate'],.5)
        self.assertEqual(out['disputes'],48)
        self.assertIsNone(out['leave_one_out'])
        self.assertIsNone(q.audit([[(True,)*4]])['rate'])
        with self.assertRaises(ValueError):
            q.audit([[(True,)*3]])

    def test_structure(self):
        rows=(b'file\tturn\talignment1\talignment2\talignment3\n'
              b';;comment\nX\t1\tnegative:x\t\t\nX\t1\t\tpositive:y\t\n')
        marks=q.votes(BytesIO(rows))
        self.assertEqual(marks[1],{b'1':{b'negative',b'positive'}})
        quartet=dict.fromkeys(range(1,5),marks)
        wrong={**quartet,1:q.votes(BytesIO(rows.replace(b'X',b'Y')))}
        selected,counts=q.sample({'x':quartet,'y':wrong,'z':{**quartet,2:None},'t':{}})
        self.assertEqual(counts,dict(total=4,included=1,missing_fields=1,unaligned=1,incomplete=1))
        self.assertEqual(len(selected[0]),1)
        with self.assertRaises(ValueError):
            q.votes(BytesIO(rows.replace(b'negative',b'bad')))

    def test_report(self):
        p=Path('docs/studio/v7')
        data=h.read(p/'quartet.json')
        self.assertEqual(data['plan'],h.sha((p/'quartet-plan.md').read_bytes()))
        for k in ('negative','positive'):
            x=data[k]
            self.assertEqual(sum(x['votes']),x['turns'])
            self.assertEqual(sum(a['changes'] for a in x['pairs']),4*x['votes'][2])
            self.assertAlmostEqual(x['rate'],4*x['votes'][2]/sum(a['disputes'] for a in x['pairs']))

    def setup_review(self,mode='basic'):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root=Path(d.name)
        demo(root,mode)
        key=r.prepare(root,['a','b','c'])
        labels=fixture(mode)[1]
        for name in ('first','second'):
            mark(root,name,labels[name]['actions'])
        return root,key,r.adjudicate(root,key),labels['adjudication']['actions']

    def test_two_decisions(self):
        for mode in ('basic','panel'):
            root,key,review,actions=self.setup_review(mode)
            with self.assertRaises(ValueError):
                second.issue(root,key,review,'C')
            lock=second.issue(root,key,review,'d')
            page=form(root,'replica')
            third=form(root,'adjudication')
            self.assertNotEqual(page['ticket'],third['ticket'])
            self.assertNotEqual(page['rows'][0]['key'],third['rows'][0]['key'])
            self.assertEqual(len(page['rows']),1)
            self.assertEqual(set(page['rows'][0]),{'key','event','observation'})
            mark(root,'adjudication',actions)
            labels_key=r.finish(root,key,review)
            original=(root/'labels.json').read_bytes()
            alias=page['rows'][0]['key']
            def reply(v):
                (root/'replica.json').write_bytes(h.encode(dict(ticket=page['ticket'],answers={alias:v})))
            reply(r.SKIP)
            with self.assertRaises(ValueError):
                second.compare(root,key,review,lock,labels_key)
            reply(next(v for v in r.ACTIONS if v not in actions.values()))
            for a,b in [('0'*64,labels_key),(lock,'0'*64)]:
                with self.assertRaises(ValueError):
                    second.compare(root,key,review,a,b)
            second.compare(root,key,review,lock,labels_key)
            out=h.read(root/'stability.json')
            self.assertTrue(out['synthetic'])
            self.assertEqual(out['disputed']['disagreements'],1)
            self.assertEqual(original,(root/'labels.json').read_bytes())
            with self.assertRaises(FileExistsError):
                second.compare(root,key,review,lock,labels_key)

    def test_too_late(self):
        root,key,review,actions=self.setup_review()
        mark(root,'adjudication',actions)
        with self.assertRaises(ValueError):
            second.issue(root,key,review,'d')
