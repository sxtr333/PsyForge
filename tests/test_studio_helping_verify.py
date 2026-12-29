"""Offline audit tests with entirely synthetic surveys."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import studio_helping_verify as audit


def survey(uid, n, y):
    day, slot = divmod(n-1, 5)
    return dict(id=uid, counter=str(n), day=str(day+1), beep=str(slot+1),
                ema_time=str(10+slot*3), helping_binary=str(y),
                social_binary='0', freetime='1', **dict.fromkeys(audit.STATE, '25'))


def history(uid):
    return [survey(uid, n, y) for n, y in zip((1, 4, 9, 11, 32, 33, 34), (1, 1, 0, 0, 0, 1, 0))]


class HelpingAuditTests(unittest.TestCase):
    def test_no_future_features(self):
        rows = history('a')
        counts, training, test = audit.reconstruct(reversed(rows))
        self.assertEqual(counts, dict(total=1, training=0, test=1, excluded={}))
        self.assertEqual(training, [])
        x, y = test[0]
        self.assertEqual(y, 0)
        self.assertEqual(x['recent'], 1/3)
        self.assertEqual(x['personal'], .5)
        self.assertEqual(x['same_slot'], .5)
        self.assertEqual(x['count'], 6)
        rows[-1].update(helping_binary='1', stressed='NA', social_binary='bad')
        rows.append(survey('a', 35, 1))
        self.assertEqual(audit.reconstruct(rows)[2], [[x, 1]])

    def test_reject_duplicate_or_reversed_prior(self):
        rows = history('a')
        with self.assertRaises(ValueError):
            audit.reconstruct(rows+rows[:1])
        rows[1]['ema_time'] = '9'
        with self.assertRaises(ValueError):
            audit.reconstruct(rows)

    def test_midnight_hours_stay_relative_to_survey_day(self):
        rows = history('a')
        rows.append(dict(survey('a', 5, 1), ema_time='25.5'))
        self.assertEqual(audit.reconstruct(rows)[2][0][0]['count'], 7)
        rows[-1]['ema_time'] = '45'  # After the following day's 19:00 survey.
        with self.assertRaises(ValueError):
            audit.reconstruct(rows)

    def test_missing_and_eligible(self):
        a, b, c = (history(i) for i in 'abc')
        a[-2]['stressed'] = 'NA'
        b[-1]['ema_time'] = b[-2]['ema_time']
        rows = a+b+c[1:]+history('d')[:-1]+history('e')+history('f')+history('g')
        counts, tr, te = audit.reconstruct(rows)
        self.assertEqual(counts['excluded'], dict(order=1, response=1, prior_or_state=2))
        self.assertEqual((len(tr), len(te)), (1, 2))

    def test_perturbed_ridge_fit(self):
        train = [({'a': x, 'b': 2}, y) for x in (3, 1) for y in (1, 0)]
        model = dict(bias=0, coefficients=dict(a=0, b=0))
        audit.check_fit(model, {'a', 'b'}, train)
        for changed in (dict(bias=.01), dict(coefficients=dict(a=-.01, b=.01)),
                        dict(coefficients=dict(b=0))):
            with self.assertRaises(ValueError):
                audit.check_fit(model | changed, {'a', 'b'}, train)

    def test_primary_comparison_is_history(self):
        forecasts = dict(last=[0]*12, history=[.25]*12, personal=[1]*12, learned=[.5]*12)
        y = [0]*12
        report, confusion = audit.summarize(forecasts, y, {'person': range(12)})
        self.assertTrue(report['advantage'])
        report.update(primary='history', advantage=False, confusion=confusion)
        result = audit.verify_metrics(forecasts, y, report)
        self.assertEqual(result['interval'], [.1875, .1875])
        report['confusion']['learned'] = [[12, 0], [0, 0]]
        with self.assertRaises(ValueError):
            audit.verify_metrics(forecasts, y, report)

    def test_unscored_archive_is_not_opened(self):
        with TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError) as error:
                audit.replay(Path(d))
            self.assertEqual(Path(error.exception.filename), Path(d)/'score.json')
