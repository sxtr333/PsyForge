"""Artificial participants only. The public reports contain no raw choices."""
from pathlib import Path
import unittest

from tools import studio_paired_choice as choice, studio_paired_repeat as repeat
from tools import studio_paired_score as first, studio_paired_repeat_score as second
from tools import studio_paired_panel as panel
from tools import studio_paired_transfer as transfer
from tools.studio_holdout import digest, read, sha


def rounds(outcome):
    for i in range(96):
        for t in (1, 2):
            bit = outcome if t == 2 else 0
            yield dict(session=str(i // 12), group=str(i // 2), ID=str(i),
                       round=t, option=choice.ACTIONS[bit], other_split=str(bit),
                       **{'option' + k: 3 for k in choice.MOODS})


def periods(outcome):
    for i in range(260):
        for t in (1, 2):
            bit = outcome if t == 2 else 0
            yield dict(Session=str(i // 10), sessionid=i // 10, ID=i,
                       Subject=i % 10, Group=i // 2, Period=t, practiceperiod=t,
                       part=2, game=1, left=bit, otherleft=bit)


class PairedTests(unittest.TestCase):
    def test_round_two_cannot_change_prompt(self):
        a, visible, outcomes = choice.inputs(rounds(0))
        b, inputs, targets = choice.inputs(rounds(1))
        self.assertEqual((len(a), len(visible)), (24, 72))
        self.assertNotEqual(outcomes, targets)
        self.assertNotEqual(a, b)
        self.assertEqual(visible, inputs)
        cfg = {'body': {}}
        self.assertNotIn('"ratings"', choice.body(cfg, inputs[0], False)['prompt'])
        self.assertIn('"ratings"', choice.body(cfg, inputs[0], True)['prompt'])
        with self.assertRaises(ValueError):
            choice.body(cfg, dict(inputs[0], y=1), True)

    def test_period_two_hidden(self):
        visible, sealed = repeat.extract(periods(0))
        other, flipped = repeat.extract(periods(1))
        self.assertEqual(visible, other)
        self.assertEqual((len(visible), len(sealed['training'])), (180, 80))
        self.assertNotEqual(sealed['testing'], flipped['testing'])
        self.assertTrue(all(set(r) == {'own','partner'} for r in visible))
        self.assertTrue(set(sealed['blocks']).isdisjoint(r['block'] for r in sealed['testing']))

    def test_asymmetric_records_rejected(self):
        for generate, parse, key, wrong in [(rounds, choice.inputs, 'other_split', '1'),
                                            (periods, repeat.extract, 'otherleft', 1)]:
            data = list(generate(0))
            data[1][key] = wrong
            with self.assertRaises(ValueError):
                parse(data)

    def test_smoothing_and_missing_combination(self):
        t = [(1, 1, 1), (0, 0, 0)]
        self.assertEqual(first.empirical(t, 1, 0), dict(base=.5, own=.6, joint=.6, repeat=1))
        self.assertAlmostEqual(first.empirical(t, 1, 1)['joint'], .68)

    def test_whole_session_intervals(self):
        labels = [dict(session=i//2, pair=[i//2]) for i in range(12)]
        for compare in (first.contrast, second.compare):
            for d in (-.125, 0.):
                r = compare([d]*12, labels)
                self.assertEqual(r['interval'], [d, d])
                self.assertEqual(r['worst_pair'], d)
                self.assertEqual(r['worst_session'], d)
                self.assertEqual(r['passes'], d < 0 and compare is first.contrast)

    def test_release_integrity(self):
        for k, prep, score in [('choice',choice,first), ('repeat',repeat,second)]:
            r = panel.reports()[k]
            stamp = r['stamp']
            manifest = stamp['manifest']
            self.assertEqual(digest(manifest), stamp['receipt'])
            self.assertEqual(sha((panel.DOCS/f'paired-{k}-plan.md').read_bytes()), prep.PLAN)
            self.assertEqual(manifest['plan'], prep.PLAN)
            self.assertEqual(manifest['source'], prep.SOURCE)
            self.assertEqual(sha(Path(score.__file__).read_bytes()), stamp['program'])
            if k == 'choice':
                self.assertEqual(sha(Path(prep.__file__).read_bytes()), manifest['program'])
            else:
                for file, value in manifest['scripts'].items():
                    self.assertEqual(sha(Path(prep.__file__).with_name(file).read_bytes()), value)
                self.assertEqual(sha((panel.DOCS/'paired-repeat-design.md').read_bytes()), manifest['design'])
            self.assertEqual(r['overall']['n'], r['stable']['n'] + r['changed']['n'])
        src = panel.JS.read_text()
        self.assertEqual(panel.generated(src), src)
        scenarios = read(panel.DOCS/'paired-scenarios.json')
        self.assertEqual(digest(scenarios), '5b8531736455f77b64eb08c05afb01fbb288c895a9557bc84db124d11554f543')
        for rows in scenarios.values():
            self.assertEqual([2*r['self']+r['partner'] for r in rows], list(range(4)))
            for row in rows:
                self.assertAlmostEqual(row['mix'], .75*row['joint']+.25*row['qwen'])

    def test_transport_uses_only_source_training(self):
        source = [(1, 0, 0), (1, 1, 1)]
        for game in (choice, repeat):
            visible = [dict(own=game.ACTIONS[1], partner=game.ACTIONS[i]) for i in (0, 1)]
            self.assertEqual(transfer.transport(source, visible, game.ACTIONS),
                             [first.empirical(source, 1, i) for i in (0, 1)])

    def test_transfer_contrasts(self):
        record = read(panel.DOCS/'paired-transfer.json')
        self.assertTrue(record['exploratory'])
        self.assertEqual(sha(Path(transfer.__file__).read_bytes()), record['program'])
        self.assertEqual(sha((panel.DOCS/'paired-transfer-plan.md').read_bytes()), record['plan'])
        for k,r in record['targets'].items():
            self.assertNotEqual(k, r['source'])
            b = r['overall']['brier']
            for mode, ref in [('partner','foreign_own'), ('local','joint')]:
                self.assertAlmostEqual(r[mode]['delta'], b['foreign_joint'] - b[ref])
                self.assertNotIn('passes', r[mode])
            self.assertEqual(b['joint'], panel.reports()[k]['overall']['brier']['joint'])
