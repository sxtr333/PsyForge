from copy import deepcopy
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import studio_chronology as c
from tests.test_studio_raters import mark, form

h = c.h


def select(ledger):
    return c.selection(ledger,{k:h.digest(k) for k in h.DOCS})


class Chronology(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)/'C'
        self.ledger, self.stream = c.example()
        self.history, self.targets, self.seen = select(self.ledger)
        self.events = self.ledger['people'][2]['events']
        self.start = self.targets['e2']['start']

    def test_all_row_orders(self):
        expected = {'e2':'Кивнул.\nСпросил, на какое число.','e3':'Кивнул.\nВышел из комнаты.'}
        for order in permutations(self.events):
            self.ledger['people'][2]['events'] = list(order)
            self.assertEqual(select(self.ledger), (self.history,self.targets,self.seen))
        for order in permutations(self.stream['e2']['turns']):
            self.stream['e2']['turns'] = list(order)
            self.assertEqual(c.extract(self.targets,self.stream,self.seen),({'total':2,'status':{'ok':2}},expected))
        self.assertLess(self.start//c.DAY, (self.start+20)//c.DAY)
        self.assertNotIn('перезвонить', self.history.decode())

    def test_history_visibility(self):
        for index,change in [(0,dict(response=True)),(0,dict(response=self.events[0]['at'])),
                             (0,dict(available=self.events[1]['at'])),(0,dict(response=self.events[0]['at']+60)),
                             (2,dict(available=4*c.DAY)),(2,dict(available=3*c.DAY)),
                             (3,dict(action='Уйти')),(4,dict(at=self.start)),(4,dict(id='TARGET2'))]:
            ledger = deepcopy(self.ledger)
            ledger['people'][2]['events'][index].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                select(ledger)

    def test_six_last(self):
        for person in self.ledger['people']:
            for event in person['events']:
                for field in ('at','response','available'):
                    if field in event:
                        event[field] += 8*c.DAY
        self.ledger['cutoff_day'] += 8
        for i in range(7):
            self.events.append(dict(id=f'm{i}',at=i*c.DAY,text=f'Старое событие {i}',
                                    response=i*c.DAY+3,available=i*c.DAY+4,action='Уйти'))
        history,_,_ = select(self.ledger)
        days = [int(r[4]) for _,r in c.intake.read_table(history,c.intake.HEAD) if r[1]=='e2']
        self.assertEqual(days,[4,5,6,9,10,11,12])

    def test_group_integrity(self):
        for change in (dict(family='F1'),dict(subject='s0'),dict(case='e1'),dict(group='Обучение'),
                       dict(events=self.events[:3]),dict(events=self.events[-3:])):
            ledger = deepcopy(self.ledger)
            ledger['people'][2].update(change)
            with self.assertRaises(ValueError):
                select(ledger)

    def assert_block(self,stream,reason):
        stats, evidence = c.extract(self.targets,stream,self.seen)
        self.assertIsNone(evidence)
        self.assertEqual(stats,dict(total=2,status={'ok':1,reason:1}))

    def test_coverage_and_link(self):
        self.assert_block({'e3':self.stream['e3']},'missing')
        for change,reason in [({'from':self.start+1},'coverage'),({'until':self.start+49},'coverage'),
                              ({'turns':[]},'absent'),({'turns':self.stream['e2']['turns'][:1]},'absent')]:
            stream = deepcopy(self.stream)
            stream['e2'].update(change)
            if 'until' in change:
                stream['e2']['turns'].pop(0)
            self.assert_block(stream,reason)
        for change,reason in [(dict(at=self.start+20),'tie'),(dict(at=self.start),'early'),
                              (dict(actor='s3'),'link'),(dict(trigger='later2'),'link'),
                              (dict(text='x'*4000),'length')]:
            stream = deepcopy(self.stream)
            stream['e2']['turns'][2].update(change)
            self.assert_block(stream,reason)

    def test_half_open(self):
        self.events.pop()
        _,windows,seen = select(self.ledger)
        self.stream['e2']['until'] += 1
        self.stream['e2']['turns'][0]['at'] = self.start+60
        self.assertNotIn('Согласился', c.extract(windows,self.stream,seen)[1]['e2'])
        self.stream['e2']['turns'][0]['at'] -= 1
        self.assertIn('Согласился', c.extract(windows,self.stream,seen)[1]['e2'])

    def test_216_time_combinations(self):
        for offsets in product((0,1,2,49,50,51),repeat=3):
            turns = self.stream['e2']['turns']
            for turn,offset in zip(turns,offsets):
                turn['at'] = self.start+offset
            stats,evidence = c.extract(self.targets,self.stream,self.seen)
            # Independent reference walks the clock instead of sorting turns.
            hits = [offsets.count(t) for t in range(1,50)]
            allowed = 0 not in offsets and max(hits)==1
            self.assertEqual(evidence is not None,allowed,offsets)
            self.assertEqual(sum(stats['status'].values()),2)
            if allowed:
                expected = [turns[offsets.index(t)]['text'] for t in range(1,50) if t in offsets]
                self.assertEqual(evidence['e2'].splitlines(),expected)

    def test_bad_input(self):
        for change in [dict(id='R3_1'),dict(id='P0_1'),dict(text='Один\nдва'),dict(at=0),dict(at=True),dict(text='  '),dict(code='Уйти')]:
            stream = deepcopy(self.stream)
            stream['e2']['turns'][0].update(change)
            with self.assertRaises(ValueError):
                c.extract(self.targets,stream,self.seen)

    def test_no_substitution(self):
        root = self.root
        root.mkdir()
        for name in h.DOCS:
            (root/(name+'.txt')).write_text(name)
        h.write(root/'ledger.json',self.ledger)
        key = c.freeze(root)
        self.stream['e2']['turns'] = self.stream['e2']['turns'][:1]
        h.write(root/'stream.json',self.stream)
        with self.assertRaises(ValueError):
            c.attach(root,key)
        self.assertEqual(h.read(root/'audit.json'),dict(total=2,status=dict(ok=1,absent=1)))
        for name in ('evidence.json','linked.json','first.html'):
            self.assertFalse((root/name).exists())
        with self.assertRaises(FileExistsError):
            c.attach(root,key)

    def test_custody(self):
        root = self.root
        report = c.demo(root)
        key,linked = report['windows'],report['linked']
        screen = c.overlap.scan(root)
        r = c.intake.raters
        job = c.overlap.prepare(root,screen,['a','b','c'])
        for role,code in [('first','Уйти'),('second','Отказаться')]:
            self.assertNotIn('target2',str(form(root,role)))
            mark(root,role,dict(e2='Уточнить',e3=code))
        review = r.adjudicate(root,job)
        mark(root,'adjudication',dict(e3='Уйти'))
        marks = r.finish(root,job,review)
        with patch('sys.argv',['run','seal',str(root)]):
            receipt = h.main()
        dest = root.parent/'P'
        args = (root,key,linked,screen,job,review,receipt,dest,marks)
        for name in ('ledger.json','stream.json','input.json','audit.json','protocol.txt','linked.json',
                     'intake.json','windows.json','evidence.json',c.intake.FUTURE,c.intake.HISTORY):
            path = root/name
            original = path.read_bytes()
            path.write_bytes(b'{}')
            with self.subTest(name=name), self.assertRaises((ValueError,KeyError,TypeError)):
                c.export(*args)
            self.assertFalse(dest.exists())
            path.write_bytes(original)
        self.assertEqual(c.export(*args),receipt)
        self.assertEqual({p.name for p in dest.iterdir()},{'input.json','receipt.json'})
        for p in dest.iterdir():
            for secret in ('target2','перезвонить','Кивнул','Вышел','available','trigger','until',key,linked):
                self.assertNotIn(secret,str(h.read(p)))
