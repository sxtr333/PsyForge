from pathlib import Path
import tempfile
import unittest

from tools import studio_raters as r, studio_holdout as h
from tests.test_studio_holdout import fixture
from tools.studio_trajectories import parse, encode


def demo(root, mode='basic'):
    data, _, _, design, _ = fixture(mode)
    for k in h.DOCS:
        content = 'Учебный документ ' + k
        if k == 'codebook':
            content = 'Оцените первое действие. Если информации мало, выберите «Недостаточно данных».'
        raw = content.encode()
        (root / (k+'.txt')).write_bytes(raw)
        if k != 'protocol':
            data[k] = h.sha(raw)
    h.write(root / 'input.json', data)
    h.write(root / 'design.json', design)
    h.write(root / 'evidence.json', {'2': 'Человек спросил, какой ответ ждали.',
                                     '3': 'Человек завершил разговор и ушёл.'})


def form(root, role):
    text = (root / (role+'.html')).read_text()
    return parse(text.split('id="packet">')[1].split('</script>')[0])


def mark(root, role, actions):
    payload = form(root, role)
    job = h.read(root / 'review.json')['job'] if role == 'adjudication' else h.read(
        root / 'assignments.json')['jobs'][role]
    answers = {alias: actions[k] for alias, k in job['items']}
    assert set(answers) == {x['key'] for x in payload['rows']}
    h.write(root / (role+'.json'), dict(ticket=payload['ticket'], answers=answers))


class ObserverPackets(unittest.TestCase):
    def folder(self, mode='basic'):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        demo(root, mode)
        return root

    def test_blind_then_seal(self):
        for mode in ('basic', 'panel'):
            root = self.folder(mode)
            key = r.prepare(root, ['a', 'b', 'c'])
            first, second = [form(root, name) for name in ('first','second')]
            self.assertNotEqual(first['ticket'], second['ticket'])
            self.assertFalse({x['key'] for x in first['rows']} & {x['key'] for x in second['rows']})
            for packet in (first, second):
                self.assertEqual(set(packet), {'book','choices','ticket','rows'})
                for row in packet['rows']:
                    self.assertEqual(set(row), {'key', 'event', 'observation'})
            expected = fixture(mode)[1]
            for k in ('first','second'):
                mark(root, k, expected[k]['actions'])
            review = r.adjudicate(root, key)
            third = form(root, 'adjudication')
            self.assertEqual(len(third['rows']), 1)
            self.assertEqual(third['rows'][0]['observation'], h.read(root/'evidence.json')['3'])
            mark(root, 'adjudication', expected['adjudication']['actions'])
            r.finish(root, key, review)
            labels = h.read(root/'labels.json')
            self.assertEqual(labels, expected)
            public = h.receipt(h.read(root/'input.json'), labels, h.documents(root),
                               h.read(root/'design.json'), '7'*64)
            self.assertTrue(public['design']['synthetic'])
            with self.assertRaises(FileExistsError):
                r.finish(root, key, review)

    def test_no_disagreement(self):
        root = self.folder()
        key = r.prepare(root, ['a','b','c'])
        for k in ('first','second'):
            mark(root, k, {'2':'Уточнить','3':'Уйти'})
        review = r.adjudicate(root, key)
        self.assertFalse((root/'adjudication.html').exists())
        r.finish(root, key, review)
        self.assertEqual(h.read(root/'labels.json')['adjudication']['actions'], {})

    def test_reject_swaps_and_omissions(self):
        root = self.folder()
        with self.assertRaises(ValueError):
            r.prepare(root, ['a','A','c'])
        key = r.prepare(root, ['a','b','c'])
        for k in ('first','second'):
            mark(root, k, {'2':'Уточнить','3':'Уйти'})
        path = root/'first.json'
        good = path.read_bytes()
        reply = parse(good)
        alias = next(iter(reply['answers']))
        for raw in ((root/'second.json').read_bytes(), encode(dict(reply, answers={})),
                    encode(dict(reply, answers={**reply['answers'],alias:r.SKIP})),
                    good.replace(b'{', b'{"answers":{},',1)):
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                r.adjudicate(root, key)
        path.write_bytes(good)
        review = r.adjudicate(root, key)
        reply['answers'][alias] = 'Поддержать'
        path.write_bytes(encode(reply))
        with self.assertRaisesRegex(ValueError, 'оценки'):
            r.finish(root, key, review)
        path.write_bytes(good)
        (root/'evidence.json').write_bytes(encode({'2':'Подмена','3':'Другой случай'}))
        with self.assertRaisesRegex(ValueError,'материалы'):
            r.finish(root, key, review)
        self.assertFalse((root/'labels.json').exists())

    def test_observation_is_plain_text(self):
        root = self.folder()
        text = '</script><img src=x onerror=alert(1)>'
        (root/'evidence.json').write_bytes(encode({'2':text,'3':text}))
        r.prepare(root, ['a','b','c'])
        self.assertNotIn(text, (root/'first.html').read_text())
        self.assertEqual(text, form(root,'first')['rows'][0]['observation'])
