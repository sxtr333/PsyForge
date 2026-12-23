import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import studio_published as s, studio_published_panel as panel


class Published(unittest.TestCase):
    def test_isolation_and_swaps(self):
        rows = s.inputs()
        seen = set()
        for key, body in s.queries(rows):
            i, arm, rev = key.split('-')
            i = int(i)
            val = json.loads(body['prompt'])
            self.assertEqual(set(val), {'ранее','ситуация','действия'})
            self.assertEqual(val['ситуация'], rows[i]['event'])
            j = (i+{'own':0, 'swap1':2, 'swap2':4, 'none':0}[arm])%6
            self.assertEqual(val['ранее'], [] if arm == 'none' else rows[j]['history'])
            ordered = list(s.ACTIONS) if rev == '0' else list(reversed(s.ACTIONS))
            self.assertEqual(val['действия'], ordered)
            self.assertEqual(body['format']['properties']['action']['enum'], ordered)
            for x in ('Аарон', 'Джулио', 'Брюс', 'https:', 'source', 'label', 'observed'):
                self.assertNotIn(x, body['prompt'])
            seen.add(s.sha(s.encode(body)))
        self.assertEqual(len(seen),48)

    def test_prediction_does_not_read_labels(self):
        calls = []
        def api(path, body=None):
            if path == 'tags':
                return {'models':[dict(name=s.MODEL, digest='fake')]}
            if path == 'version':
                return dict(version='local')
            calls.append(body)
            return dict(done=True,model=s.MODEL,done_reason='stop',prompt_eval_count=50,
                        response=json.dumps(dict(action=s.ACTIONS[1])))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('cases-plan.md','cases-input.json'):
                (root/name).write_bytes((s.DOCS/name).read_bytes())
            with patch.object(s,'DOCS',root),patch('sys.stderr'):
                first = s.predict(root/'cache', api)
                self.assertEqual(first, s.predict(root/'cache', api))
                self.assertEqual(len(calls),48)
                self.assertFalse((root/'cases-observed.json').exists())

    def test_replay_and_substitution(self):
        report = panel.data()['report']
        self.assertFalse(report['external_validation'])
        self.assertEqual(report['n_events'],6)
        raw = panel.JS.read_text()
        self.assertEqual(raw, panel.generated(raw))
        record = s.parse((s.DOCS/'cases-blind.json').read_bytes())
        with self.assertRaises(ValueError):
            s.score(record,'0'*64)
        record['answers']['0-own-0']['prompt'] = record['answers']['1-own-0']['prompt']
        with self.assertRaises(ValueError):
            s.score(record,s.sha(s.encode(record)))

    def test_metrics(self):
        data = panel.data()
        raw = json.loads((s.DOCS/'cases-blind.json').read_bytes())['answers']
        targets = [e['label'] for p in data['people'] for e in p['episodes']]
        for arm in s.ARMS:
            normal, reverse = [[raw[f'{i}-{arm}-{r}']['action'] for i in range(6)] for r in (0,1)]
            counts = data['report']['counts'][arm]
            self.assertEqual(counts['stable'],sum(a==b for a,b in zip(normal,reverse)))
            self.assertEqual(counts['hits'],[sum(a==b for a,b in zip(v,targets)) for v in (normal,reverse)])

    def test_external_chart(self):
        observations = panel.data()['followup']
        self.assertEqual(observations['scale'], 'DERS-36')
        self.assertFalse(observations['control'] or observations['prediction'])
        self.assertEqual(observations['sessions'], 24)
        self.assertEqual(len(observations['time']), 5)
        self.assertEqual([p['values'] for p in observations['people']], [
            [77,84,90,78.17,74], [122,87,77,73,71], [79,74,67,65,74]])
        self.assertTrue(all(50<=v<=130 for p in observations['people'] for v in p['values']))
