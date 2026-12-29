from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_acts as acts, studio_raters as r, studio_holdout as h
from tests.test_studio_raters import demo, mark, fixture


class Acts(TestCase):
    def test_per_category(self):
        s=acts.report(['ab','aa','ba','bb'], 'abc')
        self.assertEqual(s['matrix'],[[1,1,0],[1,1,0],[0,0,0]])
        self.assertEqual(s['kappa'],0)
        self.assertEqual(s['by_code']['a']['agreement'],.5)
        self.assertIsNone(s['by_code']['c']['agreement'])
        self.assertIsNone(acts.report(['aa'],'ab')['kappa'])
        with self.assertRaises(ValueError):
            acts.report(['az'],'ab')

    def test_exclusions(self):
        rows=[['Id1','Act1A1','Act1A2'],['2','deliver','request'],
              ['02','refuse','deliver'],['3','{}','request'],['4','commit','commit']]
        result=acts.benchmark(iter(rows))
        self.assertEqual(result['removed_rows'],2)
        self.assertEqual(result['primary']['n'],1)
        self.assertEqual(result['with_empty']['n'],2)
        self.assertEqual(result['all_rows']['n'],4)

    def test_locked_primary(self):
        for mode in ('basic','panel'):
            with TemporaryDirectory() as d:
                root=Path(d)
                demo(root,mode)
                key=r.prepare(root,['a','b','c'])
                expected=fixture(mode)[1]
                for name in ('first','second'):
                    mark(root,name,expected[name]['actions'])
                review=r.adjudicate(root,key)
                with self.assertRaises(ValueError):
                    acts.local(root,key,'0'*64)
                acts.local(root,key,review)
                s=h.read(root/'agreement.json')
                self.assertEqual(s['summary']['disagreements'],1)
                self.assertTrue(s['synthetic'])
                self.assertFalse(s['provenance_verified'])
                with self.assertRaises(FileExistsError):
                    acts.local(root,key,review)
                file=root/'first.json'
                answers=h.read(file)
                for k,v in answers['answers'].items():
                    answers['answers'][k]=next(a for a in acts.ACTIONS if a!=v)
                file.write_bytes(h.encode(answers))
                with self.assertRaises(ValueError):
                    acts.local(root,key,review)

    def test_published_counts(self):
        docs=Path('docs/studio/v7')
        s=h.read(docs/'acts.json')
        self.assertEqual(s['plan'],h.sha((docs/'acts-plan.md').read_bytes()))
        for key in ('primary','with_empty','all_rows'):
            p=s[key]
            m=p['matrix']
            n=sum(map(sum,m))
            self.assertEqual(n,p['n'])
            observed=sum(row[i] for i,row in enumerate(m))/n
            chance=sum(sum(row)*sum(col) for row,col in zip(m,zip(*m)))/n**2
            self.assertAlmostEqual((observed-chance)/(1-chance),p['kappa'])

    def test_second_slot(self):
        rows=[['Id1','Act1A1','Act1A2','Act2A1','Act2A2'],
              ['1','deliver','request','{}','{}'],
              ['2','commit','refuse','refuse','commit'],
              ['3','remind','request','greet','greet'],
              ['4','commit','commit','{}','{}']]
        self.assertEqual(acts.secondary(iter(rows)),dict(disagreements=3,swapped=1,any_common=2))
