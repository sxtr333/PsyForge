from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_overlap as o
from tests.test_studio_raters import demo, mark, fixture

s=o.s
h=s.h


def story(*events):
    steps=[{'event':event} for event in events]
    return dict(steps[-1],history=steps[:-1])


class OverlapTests(TestCase):
    def test_windows(self):
        base=story('Вчера шёл дождь.','Друг задержался','Предложили встречу')
        for other in [story('вчера ШЕЛ дождь!','Другое','Друг задержался'),
                      story('Друг задержался','Предложили встречу','Третья ситуация'),
                      story('Другое','Друг задержался','Предложили встречу')]:
            for parts in [([base],[other]),([base,other],[]),([],[base,other])]:
                issues=o.overlaps(dict(zip(('development','test'),parts)))
                self.assertTrue(issues)
                self.assertNotIn('Друг',str(issues))

    def test_no_evidence(self):
        for b in [('a','b','b'),('c','b','a'),('x','b','x'),('x','x','x')]:
            self.assertFalse(o.overlaps(dict(development=[story('a','x','c','x')],test=[story(*b)])))

    def test_reference(self):
        from random import Random
        rng=Random(7)
        for _ in range(1000):
            a,b=[rng.choices('abcde',k=rng.randint(3,7)) for _ in range(2)]
            shared=set(combinations(a,2)) & set(combinations(b,2))
            self.assertEqual(bool(o.overlaps(dict(development=[story(*a)],test=[story(*b)]))),
                             any(x!=y for x,y in shared))

    def folder(self,mode):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root=Path(d.name)/'C'
        root.mkdir()
        demo(root,mode)
        return root

    def test_blocks_prior_miss(self):
        root=self.folder('basic')
        data=h.read(root/'input.json')
        data['test'][0]['history']=[dict(t,action='Уйти') for t in data['development'][0]['history']]
        (root/'input.json').write_bytes(h.encode(data))
        self.assertEqual(s.snapshot(root)['findings'],[])
        with self.assertRaises(ValueError):
            o.scan(root)
        report=h.read(root/'overlap.json')
        self.assertTrue(report['overlaps'])
        with self.assertRaises(ValueError):
            o.prepare(root,h.digest(report),['a','b','c'])
        self.assertFalse((root/'first.html').exists())

    def test_custody(self):
        for mode in ('basic','panel'):
            root=self.folder(mode)
            key=o.scan(root)
            job=o.prepare(root,key,['a','b','c'])
            labels=fixture(mode)[1]
            for role in ('first','second'):
                mark(root,role,labels[role]['actions'])
            review=s.raters.adjudicate(root,job)
            mark(root,'adjudication',labels['adjudication']['actions'])
            marks=s.raters.finish(root,job,review)
            nonce='f'*64
            h.write(root/'private.json',dict(nonce=nonce))
            receipt=h.write(root/'receipt.json',h.receipt(h.read(root/'input.json'),labels,
                            h.documents(root),h.read(root/'design.json'),nonce))
            dest=root.parent/'P'
            args=(job,review,receipt,dest)
            with self.assertRaises(ValueError):
                o.export(root,'0'*64,*args,marks=marks)
            self.assertFalse(dest.exists())
            o.export(root,key,*args,marks=marks)
            self.assertEqual({p.name for p in dest.iterdir()},{'receipt.json','input.json'})
