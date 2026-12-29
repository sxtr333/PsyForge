"""Synthetic checks only. No contact with study data, models or the network."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import studio_recal_verify as audit
from tools import studio_recal as scorer
from tools import studio_recal_inputs as inputs
from tests.test_studio_helping_verify import survey


def history(uid, development):
    signals = (1, 4, 9, 11, 17, 18, 19, 28, 29, 33, 34)
    rows = [survey(uid, i, i%2) for i in signals]
    if not development:
        rows[-1]['helping_binary'] = 'NA'
    return rows


class RecalAudit(unittest.TestCase):
    def test_day_split_and_old_predictions_excluded(self):
        rows = history('a',True) + history('b',False)
        actual, train, test = inputs.partition(rows)
        independent = audit.reconstruct(reversed(rows))
        self.assertEqual([i for i, y in independent], actual)
        by_day = {item['day']: item['x'] for item, y in independent}
        self.assertEqual(by_day['4']['count'], 6)
        self.assertEqual(by_day['6']['count'], 8)
        self.assertEqual(by_day['4']['personal'], 4/6)
        self.assertEqual(by_day['6']['same_slot'], .65)
        self.assertEqual(len(train), 1)
        self.assertEqual(len(test), 1)

    def test_target_changes_never_reach_inputs(self):
        for dev, target in [(True,19), (False,29)]:
            rows = history('x',dev)
            [(item,y)] = audit.reconstruct(rows)
            for row in rows:
                if int(row['counter'])>=target:
                    row.update(stressed='NA', social_binary='invalid')
                    if row['helping_binary']!='NA':
                        row.update(helping_binary='0')
            self.assertEqual(y,1)
            self.assertEqual(audit.reconstruct(rows),[(item,0)])

    def test_bad_history_and_incomplete_records(self):
        for dev in (True,False):
            rows = history('a',dev)
            with self.assertRaises(ValueError):
                audit.reconstruct(rows+rows[:1])
            rows[1]['ema_time'] = '8'
            with self.assertRaises(ValueError):
                audit.reconstruct(rows)
            self.assertEqual(audit.reconstruct(history('b',dev)[4:]),[])
        self.assertEqual(audit.reconstruct(history('a',True)[:5]+history('a',True)[6:]),[])

    def test_changed_cache_cannot_pass(self):
        settings = {'prompt': inputs.TASKS, 'body': {}}
        item = {'day':'4', 'x':{'a':.5}}
        body = {'prompt':inputs.TASKS['4']+'{"a":0.5}'}
        key = audit.token([settings,body])
        q = {'p':.65,'key':audit.token(item)}
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/key).write_text('0.65')
            self.assertEqual(audit.check_cache(folder,item,settings,q), .65)
            (folder/key).write_text('0.64')
            with self.assertRaises(ValueError):
                audit.check_cache(folder,item,settings,q)

    def test_qwen_as_reference_and_combined_control(self):
        p = dict(last=[0]*12,personal=[0]*12,learned=[.25]*12,qwen=[.5]*12,
                 combined=[.5]*12,history=[.25]*12)
        y = [0]*12
        report = scorer.evaluate([dict(zip(p,values)) for values in zip(*p.values())],y)
        primary = audit.verify_metrics(p,y,report)
        self.assertEqual(primary['interval'],[-.1875,-.1875])
        self.assertTrue(report['advantage'])
        self.assertEqual(report['combined_vs_history']['delta'],.1875)
        report['combined_vs_history']['delta'] = 0
        with self.assertRaises(ValueError):
            audit.verify_metrics(p,y,report)

    def test_score_required_before_other_files(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError) as err:
                audit.replay(Path(tmp),'pending')
            self.assertEqual(Path(err.exception.filename),Path(tmp)/'score.json')
