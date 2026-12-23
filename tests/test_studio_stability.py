import json
import unittest

from tools import studio_label_stability as study, studio_stability_score as scoring
from tools.studio_label_stability import CODES, DOCS, encode, sha, parse


class LabelStability(unittest.TestCase):
    def test_numeric_and_named(self):
        view = dict(ситуация='X', ранее=['Y'], ответ='Z')
        self.assertEqual(study.request('A', view), study.last.request(view))
        for mode in study.MODES:
            body = study.request(mode, view)
            prompt = json.loads(body['prompt'])
            codes = prompt.pop('коды')
            self.assertEqual(prompt, view)
            for i, name in enumerate(study.order(mode)):
                raw = i if mode.startswith('A') else name
                self.assertEqual(name, codes[str(i)] if mode.startswith('A') else codes[i])
                self.assertEqual(study.decode(mode, raw), name)
                self.assertIn(raw, body['format']['properties']['code']['enum'])
        self.assertEqual(study.decode('Ar', 0), CODES[-2])
        self.assertEqual(study.decode('Ar', 10), CODES[-1])
        for bad in (False, 11, -1, '1'):
            with self.assertRaises(ValueError):
                study.decode('A', bad)
        with self.assertRaises(ValueError):
            study.request('C', dict(**view, intent='Leak'))

    def test_skips(self):
        a, b, skip = CODES[0], CODES[1], CODES[-1]
        pairs = [(skip, skip), (a, skip), (skip, b)]
        self.assertIsNone(scoring.stability(pairs)['rate'])
        self.assertEqual(scoring.stability(pairs+[(a, a), (b, a)]),
                         dict(total=5, both_rated=2, agree_rated=1, rate=0.5,
                              switched=1, agree_all=2, double_abstain=1, single_abstain=2))

    def test_replay_and_substitution(self):
        blind = parse(study.BLIND.read_bytes())
        report = parse((DOCS / 'stability-score.json').read_bytes())
        self.assertEqual(report, scoring.evaluate(blind, report['blind']))
        with self.assertRaises(ValueError):
            scoring.evaluate(blind, '0'*64)
        for field in ('prompt', 'mark', 'raw'):
            row = next(iter(blind['answers']['73012'].values()))['A']
            saved = row[field]
            row[field] = 'invalid'
            with self.assertRaises(ValueError):
                scoring.evaluate(blind, sha(encode(blind)))
            row[field] = saved
        blind['identity']['plan'] = '0'*64
        with self.assertRaises(ValueError):
            scoring.evaluate(blind, sha(encode(blind)))
