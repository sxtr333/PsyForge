"""Synthetic custody chain, including edits between coding and sealing."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools import studio_screen as s
from tools import studio_holdout as h, studio_raters as r
from tests.test_studio_raters import demo, mark, fixture


class ScreeningTests(TestCase):
    def folder(self, mode='basic'):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root = Path(d.name)/'C'
        root.mkdir()
        demo(root,mode)
        return root

    def setup_forms(self, mode='basic', conflict=True):
        root = self.folder(mode)
        key = h.write(root/'screen.json',s.snapshot(root))
        assignments = s.prepare(root,key,['a','b','c'])
        expected = fixture(mode)[1]
        for role in ('first','second'):
            mark(root,role,expected[role if conflict else 'first']['actions'])
        review = r.adjudicate(root,assignments)
        if conflict:
            mark(root,'adjudication',expected['adjudication']['actions'])
        self.marks = r.finish(root,assignments,review)
        return root,key,assignments,review

    def seal(self,root):
        nonce = 'f'*64
        h.write(root/'private.json',dict(nonce=nonce))
        return h.write(root/'receipt.json',h.receipt(h.read(root/'input.json'),h.read(root/'labels.json'),
                       h.documents(root),h.read(root/'design.json'),nonce))

    def test_export_only_input_and_receipt(self):
        for mode in ('basic','panel'):
            for conflict in (False,True):
                args = self.setup_forms(mode,conflict)
                root = args[0]
                dest = root.parent/'P'
                receipt = self.seal(root)
                self.assertEqual(s.export(*args,receipt,dest,marks=self.marks),receipt)
                self.assertEqual({p.name for p in dest.iterdir()},{'input.json','receipt.json'})
                for p in dest.iterdir():
                    self.assertEqual(p.read_bytes(),(root/p.name).read_bytes())
                with self.assertRaises(FileExistsError):
                    s.export(*args,receipt,dest,marks=self.marks)

    def test_resealed_forged_labels(self):
        args = self.setup_forms()
        root = args[0]
        file = root/'labels.json'
        labels = h.read(file)
        labels['adjudication']['actions']['3'] = 'Уйти'
        file.write_bytes(h.encode(labels))
        receipt = self.seal(root)
        dest = root.parent/'P'
        with self.assertRaises(ValueError):
            s.export(*args,receipt,dest,marks=self.marks)
        self.assertFalse(dest.exists())

    def test_frozen_marks_forms_and_report(self):
        args = self.setup_forms('panel')
        root = args[0]
        dest = root.parent/'P'
        receipt = self.seal(root)
        for name in ('first.html','second.html','adjudication.html','first.json','second.json',
                     'adjudication.json','review.json','assignments.json','input.json','screen.json',
                     'evidence.json','receipt.json','private.json','source.txt','labels.json'):
            path = root/name
            original = path.read_bytes()
            path.write_bytes(b'{}')
            with self.subTest(name=name), self.assertRaises((ValueError,KeyError,TypeError)):
                s.export(*args,receipt,dest,marks=self.marks)
            self.assertFalse(dest.exists())
            path.write_bytes(original)
        self.assertEqual(s.export(*args,receipt,dest,marks=self.marks),receipt)

    def test_cross_case_capture_no_text_in_report(self):
        root = self.folder('panel')
        path = root/'input.json'
        data = h.read(path)
        data['development'][1]['profile']['needs'][0] = 'ЧЕЛОВЕК завершил разговор и ушел!'
        data['test'][0]['history'][0]['who'] = 'Адрес a@example.org'
        data['test'][1]['event'] = 'Вопрос. Ответ: Уточнить'
        path.write_bytes(h.encode(data))
        report = s.snapshot(root)
        self.assertIn(['development',2,'profile.needs.1','observation_overlap'],report['findings'])
        self.assertIn(['test',1,'history.1.who','contact'],report['findings'])
        self.assertIn(['test',2,'target.event','answer_hint'],report['findings'])
        self.assertNotIn('ЧЕЛОВЕК',str(report))
        self.assertNotIn('example.org',str(report))
        key = h.write(root/'screen.json',report)
        with self.assertRaises(ValueError):
            s.prepare(root,key,['a','b','c'])
        self.assertFalse((root/'assignments.json').exists())

    def test_contact_in_hidden_observation_and_unicode(self):
        self.assertIn('contact',s.flags('Телефон +7 (000) 555-01-00'))
        self.assertIn('control',s.flags('Гость\u200b вошёл'))
        root = self.folder()
        evidence = h.read(root/'evidence.json')
        evidence['2'] = 'Написал на адрес example@example.org.'
        (root/'evidence.json').write_bytes(h.encode(evidence))
        self.assertIn(['test',1,'observation','contact'],s.snapshot(root)['findings'])

    def test_wrong_report_key_before_forms(self):
        root = self.folder()
        h.write(root/'screen.json',s.snapshot(root))
        with self.assertRaises(ValueError):
            s.prepare(root,'0'*64,['a','b','c'])
        self.assertFalse((root/'first.html').exists())

    def test_replay_synthetic_probes(self):
        from tools import studio_screen_check as c
        self.assertEqual(c.report(), s.read(s.PLAN.with_name('screen-score.json')))

    def test_csv_integrity_and_marks_receipt(self):
        from tools import studio_intake as intake
        with TemporaryDirectory() as directory:
            root = Path(directory)/'C'
            intake.template(root,True)
            frozen = intake.freeze(root,dict(mode='basic',development=2,test=2,synthetic=True))
            path = root/intake.FUTURE
            original = (root/'пример.csv').read_bytes()
            path.write_bytes(original)
            intake.attach(root,frozen)
            key = h.write(root/'screen.json',s.snapshot(root))
            job = s.prepare(root,key,['a','b','c'])
            for role in ('first','second'):
                mark(root,role,{'e2':'Уточнить','e3':'Уйти'})
            review = r.adjudicate(root,job)
            marks = r.finish(root,job,review)
            receipt = self.seal(root)
            dest = root.parent/'P'
            args = root,key,job,review,receipt,dest
            for first, second in [(None,marks),('0'*64,marks),(frozen,'0'*64)]:
                with self.assertRaises(ValueError):
                    s.export(*args,marks=second,intake=first)
            path.write_bytes(original.replace('ушёл'.encode(),'остался'.encode()))
            with self.assertRaises(ValueError):
                s.export(*args,marks=marks,intake=frozen)
            self.assertFalse(dest.exists())
            path.write_bytes(original)
            self.assertEqual(s.export(*args,marks=marks,intake=frozen),receipt)
