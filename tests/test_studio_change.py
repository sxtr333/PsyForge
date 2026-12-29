from copy import deepcopy
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tools import studio_change as c
from tests.test_studio_holdout import fixture
from tests.test_studio_memory_control import frozen


def saved(mode):
    data, labels, docs, design, nonce, receipt, plan, _, record, key, *_ = frozen(mode)
    public = c.h.receipt(data,labels,docs,design,nonce)
    api = c.h.offline_api(plan['model_plan'], mode)
    ticket = c.lock(data, public, receipt, api)
    return [data,labels,docs,design,nonce,receipt,ticket,c.digest(ticket),record,key]


class Change(unittest.TestCase):
    def test_archived_binary_summary_without_original_labels(self):
        # The old demo only contains aggregates. Check the two synthetic patterns
        # algebraically, without claiming a replay of the custodian's receipt.
        demo = c.read(c.PROTOCOL.with_name('change-demo.json'))
        self.assertTrue(demo['synthetic'])
        self.assertEqual(set(demo['modes']), {'basic','panel'})
        for mode, item in demo['modes'].items():
            data = fixture(mode)[0]
            ticket, record, report = (item[k] for k in ('change-lock','forecast','change-score'))
            self.assertEqual(c.digest(ticket), report['registration'])
            self.assertEqual(c.digest(record), report['forecast'])
            self.assertEqual(ticket['plan']['receipt'], report['receipt'])
            self.assertEqual(c.digest(ticket['plan']), record['registration'])
            spec = ticket['plan']['model_plan']
            self.assertEqual(spec['inputs'], c.digest(data))
            self.assertEqual(record['forecast']['plan'], spec)
            self.assertEqual(ticket['controls'], c.digest(c.controls(data)))
            self.assertEqual(report['assessment'], 'synthetic')
            self.assertFalse(report['provenance_verified'])
            probs = c.derived(data, record['forecast'], mode)
            # Both histories have identical predicted probabilities for all models.
            self.assertEqual(probs['2'], probs['3'])
            for name in ('resolved','first','second'):
                outcomes = {'2':c.ACTIONS[0], '3':c.ACTIONS[0] if name == 'first'
                            else c.last(data['test'][1])}
                self.assertEqual(c.evaluate(data, probs, outcomes, spec), report['results'][name])

    def test_sealed_outcomes_do_not_enter_either_mode(self):
        for mode in ('basic','panel'):
            initial = fixture(mode)
            alternate = deepcopy(initial)
            alternate[1]['adjudication']['actions']['3'] = c.last(initial[0]['test'][1])
            payloads, forecasts, scores = [], [], []
            for inputs in (initial, alternate):
                public = c.h.receipt(*inputs)
                receipt = c.digest(public)
                calls = []
                api = c.h.offline_api(saved(mode)[6]['plan']['model_plan'], mode)
                def local(path, body=None):
                    if path != 'generate':
                        return api(path)
                    calls.append(c.h.encode(body))
                    return dict(done=True, done_reason='stop', prompt_eval_count=50,
                                model=body['model'], response='{"code":2}')
                with TemporaryDirectory() as directory:
                    folder = Path(directory)
                    c.write(folder/'input.json', inputs[0])
                    c.write(folder/'receipt.json', public)
                    registration = c.operator(folder, receipt, api=local)
                    key = c.operator(folder, receipt, registration, local)
                    record = c.read(folder/'forecast.json')
                    ticket = c.read(folder/'change-lock.json')
                self.assertEqual(len(calls), 2 if mode == 'basic' else 20)
                payloads.append(calls)
                forecasts.append(record['forecast'])
                scores.append(c.score(*inputs, receipt, ticket, registration, record, key))
            self.assertEqual(payloads[0], payloads[1])
            self.assertEqual(forecasts[0], forecasts[1])
            for field in ('receipt','registration','forecast'):
                self.assertNotEqual(scores[0][field], scores[1][field])
            before, after = [s['results'] for s in scores]
            self.assertEqual(before['first'], after['first'])
            self.assertEqual(before['second'], after['second'])
            self.assertEqual(before['resolved']['observed'], 1.)
            self.assertEqual(after['resolved']['observed'], .5)

    def test_panel_uses_registered_arm_and_latest_observation(self):
        data = fixture('panel')[0]
        spec = saved('panel')[6]['plan']['model_plan']
        latest = c.ACTIONS.index(c.last(data['test'][0]))
        forecast = dict(plan=spec, base=[1.]+[0.]*9,
                        results={model+'/'+arm:dict.fromkeys(('2','3'), 0)
                                 for model in c.h.panel.MODELS for arm in c.h.panel.ARMS})
        forecast['results'][spec['primary']]['2'] = latest
        probs = c.derived(data, forecast, 'panel')
        self.assertEqual(probs['2']['primary'], .5)
        self.assertEqual(probs['3']['primary'], 1.)

    def test_late_attachment_stops_generation(self):
        args = saved('basic')
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            c.write(folder/'input.json', args[0])
            c.write(folder/'receipt.json', c.h.receipt(*args[:5]))
            c.write(folder/'change-lock.json', args[6])
            api = c.h.offline_api(args[6]['plan']['model_plan'], 'basic')
            generated = []
            def local(path, body=None):
                if path != 'generate':
                    return api(path)
                generated.append(body)
                (folder/'extra.csv').touch()
                return dict(done=True, done_reason='stop', prompt_eval_count=50,
                            model=body['model'], response='{"code":2}')
            with self.assertRaisesRegex(ValueError, 'папке оператора'):
                c.operator(folder, args[5], args[7], local)
            self.assertEqual(len(generated), 1)
            self.assertFalse((folder/'forecast.json').exists())

    def test_exact_binary_errors_and_repeated_sampling(self):
        data = fixture('basic')[0]
        codes = c.ACTIONS
        data['development'][0]['action'] = codes[2]
        data['development'][1]['history'][-1]['action'] = codes[1]
        forecast = dict(base=[.5,0,.5]+[0]*7, predictions={'2':2,'3':6})
        probs = c.derived(data,forecast,'basic')
        self.assertEqual(probs['2']['primary'],.25)
        self.assertEqual(probs['3']['primary'],.75)
        self.assertEqual(probs['2']['development_change'],.5)
        spec = dict(n=2, seed=73043, bootstrap=5000)
        r = c.evaluate(data,probs,{'2':codes[2],'3':codes[7]},spec)
        self.assertTrue(r['variation'])
        self.assertEqual(r['observed'],.5)
        self.assertEqual(r['brier']['primary'],.0625)
        self.assertEqual(r['brier']['repeat'],.5)
        self.assertEqual(r['comparisons'][c.PRIMARY]['delta'],-.1875)
        self.assertEqual(r['comparisons']['repeat']['interval'],[-.9375,.0625])
        self.assertEqual(r['comparisons']['repeat']['leave_one_out_max'],.0625)
        self.assertIsNone(r['changed']['brier'])
        self.assertIsNone(r['stable']['brier'])
        v = c.compare([.5,-.5],spec)
        self.assertEqual(v['interval'],[-.5,.5])
        rng = random.Random(73043)
        sample = sorted(sum(rng.choices([.25,-.5,.875],k=3))/3 for _ in range(5000))
        v = c.compare([.25,-.5,.875],dict(spec,n=3))
        self.assertEqual(v['interval'], [sample[124],sample[4874]])

    def test_rate_is_not_target_marginal(self):
        data = fixture('basic')[0]
        data['development'][0]['history'][-1]['action'] = c.ACTIONS[0]
        p = c.controls(data)['2']
        self.assertEqual(p['development_change'], .5)
        self.assertEqual(p['base'], 1.)
        self.assertEqual(p['repeat'], 0.)

    def test_other_and_variation(self):
        data = fixture('basic')[0]
        data['test'][1]['history'][-1]['action'] = 'Другое'
        probs = c.derived(data,saved('basic')[8]['forecast'],'basic')
        y = {'2':c.ACTIONS[2],'3':'Другое'}
        r = c.evaluate(data,probs,y,dict(n=2,seed=73043,bootstrap=5000))
        self.assertFalse(r['variation'])
        self.assertEqual((r['observed'],r['previous_other'],r['target_other']),(0,1,1))
        self.assertEqual(r['changed'],dict(n=0,brier=None))

    def test_descriptive_threshold(self):
        y = {str(i):c.ACTIONS[int(i >= 10)] for i in range(20)}
        data = dict(test=[dict(id=k,history=[dict(action=c.ACTIONS[0])]) for k in y])
        p = {k:dict(primary=.75,development_change=.5) for k in y}
        out = c.evaluate(data,p,y,dict(n=20,seed=73043,bootstrap=5000))
        self.assertEqual(out['stable']['brier']['primary'], .5625)
        self.assertEqual(out['changed']['brier']['primary'], .0625)

    def test_frozen_and_transposed_labels(self):
        for mode in ('basic','panel'):
            args = saved(mode)
            result = c.score(*args)
            self.assertFalse(result['provenance_verified'])
            self.assertEqual(result['assessment'],'synthetic')
            self.assertFalse(result['results']['resolved']['variation'])
            self.assertNotIn('Сосед',str(result))
            self.assertEqual(result['results']['resolved']['brier']['primary'],
                             .25 if mode == 'basic' else 0)
            data, labels, docs, design, nonce = args[:5]
            labels['adjudication']['actions']['3'] = c.last(data['test'][1])
            with self.assertRaises(ValueError):
                c.score(*args)
            before = args[6]
            public = c.h.receipt(*args[:5])
            api = c.h.offline_api(before['plan']['model_plan'],mode)
            after = c.lock(data, public, c.digest(public), api)
            self.assertNotEqual(c.digest(before), c.digest(after))
            self.assertEqual(before['controls'],after['controls'])
            self.assertEqual(before['plan']['model_plan'],after['plan']['model_plan'])

    def test_ticket_and_forecast(self):
        for field in ('program','controls','normalizer','protocol'):
            args = saved('panel')
            args[6][field] = '0'*64
            args[7] = c.digest(args[6])
            with self.assertRaises(ValueError):
                c.score(*args)
        args = saved('basic')
        args[8]['forecast']['base'].reverse()
        with self.assertRaises(ValueError):
            c.score(*args)

    def test_preflight_before_api(self):
        for mode in ('basic','panel'):
            data,labels,docs,design,nonce = fixture(mode)
            row = data['test'][1]
            other = data['development'][0]
            for a,b in zip(row['history'],other['history']):
                a.update(action=b['action'],event=b['event'].upper()+'  ',day=a['day']+5)
            row.update(day=row['day']+5,event=other['event'].casefold())
            public = c.h.receipt(data,labels,docs,design,nonce)
            api = Mock()
            with self.assertRaises(ValueError):
                c.lock(data,public,c.digest(public),api)
            api.assert_not_called()
        for bad in ('Сосед ','сосед','  Сосед'):
            data = fixture('panel')[0]
            data['test'][0]['who'] = bad
            with self.assertRaises(ValueError):
                c.check_rows(data)

    def test_extra_files_and_links(self):
        args = saved('basic')
        public = c.h.receipt(*args[:5])
        for predict in (True,False):
            with TemporaryDirectory() as name:
                root = Path(name)
                p = root/'operator'
                p.mkdir()
                api = Mock()
                c.write(p/'input.json',args[0])
                c.write(p/'receipt.json',public)
                if predict:
                    c.write(p/'change-lock.json',args[6])
                def rejected():
                    with self.assertRaises(ValueError):
                        c.operator(p,args[5],args[7] if predict else None,api)
                    api.assert_not_called()
                for path in ('first.html','evidence.json','наблюдения.csv','.secret'):
                    (p/path).touch()
                    rejected()
                    (p/path).unlink()
                (p/'nested').mkdir()
                rejected()
                (p/'nested').rmdir()
                original = (p/'input.json').rename(root/'external')
                (p/'input.json').symlink_to(original)
                rejected()
                (p/'input.json').unlink()
                (p/'input.json').hardlink_to(original)
                rejected()

    def test_full_workflow(self):
        data,labels,docs,design,nonce,receipt,ticket,registration,record,key = saved('basic')
        public = c.h.receipt(data,labels,docs,design,nonce)
        payloads = []
        def api(path, body=None):
            if path != 'generate':
                return c.h.offline_api(ticket['plan']['model_plan'],'basic')(path)
            payloads.append(body['prompt'])
            return dict(done=True,done_reason='stop',prompt_eval_count=50,model=body['model'],response='{"code":2}')
        with TemporaryDirectory() as name:
            root = Path(name)
            folder = root/'operator'
            folder.mkdir()
            c.write(folder/'input.json',data)
            c.write(folder/'receipt.json',public)
            self.assertEqual(c.operator(folder,receipt,api=api), registration)
            key = c.operator(folder,receipt,registration,api)
            self.assertEqual(len(payloads),2)
            for prompt in payloads:
                for text in ['family','subject','rater','receipt','adjudication','Ситуация 0']:
                    self.assertNotIn(text,prompt)
            for file in ('input.json','change-lock.json','forecast.json'):
                (folder/file).rename(root/file)
            for doc in docs:
                (root/(doc+'.txt')).write_text('synthetic '+doc)
            for f, v in [('labels',labels), ('design',design), ('private',dict(nonce=nonce))]:
                c.write(root/(f+'.json'),v)
            args = ['run','score',name,'--receipt',receipt,'--registration',registration,'--key',key]
            with patch('sys.argv',args):
                self.assertEqual(c.main(), c.digest(c.read(root/'change-score.json')))
                with self.assertRaises(FileExistsError):
                    c.main()
