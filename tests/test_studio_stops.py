from pathlib import Path
from unittest.mock import patch
import json
import unittest

from psyforge.studio import course
from tests.test_studio_courses import Roles,encounter
from tools import studio_stops as review, studio_stop_reader as reader


class Choice(Roles):
    def __init__(self,line,*,code=None,legacy=False):
        super().__init__()
        self.phrase=line
        self.code=code
        self.original_stops=legacy

    def ask(self,role,task,view,options,seed):
        reply=super().ask(role,task,view,options,seed)
        if role=='Клиент' and view.get('выбрано')==[]:
            reply['line']=self.phrase
            if self.code:
                reply.update(intent=self.code,code=options.index(self.code))
        return reply


class Stops(unittest.TestCase):
    def test_choice_echo_and_explicit_stop(self):
        choice='Давайте остановимся на третьем образе.'
        f,_,s=encounter(0,Choice(choice),[])
        self.assertEqual(s['stop_policy'],3)
        self.assertTrue(s['cast'])
        self.assertTrue(any('figures' in frame for frame in f))
        actions=[(Choice(choice,legacy=True),'слова клиента'),
                 (Choice(choice,code='Завершить'),'код'),
                 (Choice(choice+' Но я не хочу продолжать.'),'слова клиента'),
                 (Choice('Остановимся на этом образе. Стоп!'),'слова клиента'),
                 (Choice('Я выбираю образ. Давайте остановимся на сегодня.'),'слова клиента')]
        for actor,reason in actions:
            log=[]
            frames,_,s=encounter(0,actor,log)
            self.assertEqual(s['outcome'],'Остановка')
            self.assertEqual(frames[-1]['stop_reason'],reason)
            self.assertEqual(frames[-1]['line'],actor.phrase)
            self.assertFalse(any('figures' in f for f in frames))
            self.assertEqual(encounter(0,Roles(),log)[2]['course']['path'],course.PATHS[6])
            if actor.original_stops:
                self.assertNotIn('stop_policy',s)

    def test_explicit_code_always_wins(self):
        for tech in range(6):
            log=[]
            actor=Roles(intent='Завершить')
            encounter(tech,actor,log)
            frames,_,s=encounter(tech,actor,log)
            self.assertEqual(s['outcome'],'Остановка')
            self.assertEqual(frames[-1]['stop_reason'],'код')
            self.assertIsNone(s['skill'])

    def test_measured_errors_and_control_cases(self):
        self.assertFalse(course.asks_to_stop('Давайте закончим то, что мы начали.'))
        self.assertFalse(course.asks_to_stop('В следующий раз я хочу сделать паузу.'))
        self.assertTrue(course.asks_to_stop('Мне нужна пауза.'))
        self.assertTrue(course.asks_to_stop('Пожалуйста, прервём нашу встречу прямо сейчас.'))
        r=review.evaluate()
        self.assertEqual(r,json.loads((review.DOCS/'stop-review3.json').read_bytes()))
        self.assertEqual(r['final']['positive'],24)
        self.assertEqual(sum(r['final']['current'][k] for k in ('missed','false_stop')),14)

    def test_no_answer_leak(self):
        seen=set()
        for line in reader.lines():
            for reverse in [False,True]:
                body=reader.payload(line,reverse)
                data=json.loads(body['prompt'])
                self.assertEqual(data,dict(реплика=line,варианты=['Нет','Да'] if reverse else ['Да','Нет']))
                self.assertEqual(body['format']['properties']['answer']['enum'],data['варианты'])
                seen.add(reader.sha(reader.encode(body)))
        self.assertEqual(len(seen),122)

    def test_blind_second_reading(self):
        from tools import studio_stop_panel as panel
        key='311022eef97db8d6754a81c8a16da4ef717242dde8e8f6591c651f7ad7230b6b'
        report=json.loads((review.DOCS/'stop-reader-score.json').read_bytes())
        answers=json.loads((review.DOCS/'stop-reader-blind.json').read_bytes())
        self.assertEqual(reader.score(answers,key),report)
        answers['predictions'][0][0]['stop']=not answers['predictions'][0][0]['stop']
        with self.assertRaises(ValueError):
            reader.score(answers,key)
        self.assertEqual(panel.generated(panel.JS.read_text()),panel.JS.read_text())
        self.assertEqual(len(panel.data()['readings']),13)

    def test_no_access_to_new_labels(self):
        import tempfile
        from tools import studio_unseen_stops as unseen
        calls=[]
        def local(route,body=None):
            if route=='tags':
                return dict(models=[dict(name=unseen.MODEL,digest=unseen.DIGEST)])
            if route=='version':
                return dict(version='offline')
            self.assertEqual(set(json.loads(body['prompt'])),{'реплика','варианты'})
            calls.append(body)
            return dict(done=True,model=unseen.MODEL,done_reason='stop',prompt_eval_count=120,response='{"answer":"Да"}')
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            for name in ('stop-unseen-plan.md','stop-unseen.json'):
                (folder/name).write_bytes((review.DOCS/name).read_bytes())
            with patch.object(unseen,'DOCS',folder):
                table=unseen.predict(folder/'cache',local)
                self.assertEqual(table,unseen.predict(folder/'cache',local))
                self.assertEqual(len(calls),64)
                self.assertFalse((folder/'stop-answers.json').exists())

    def test_second_cohort(self):
        from tools import studio_unseen_stops as unseen
        key='17c5698bde77bbee9cde14fcf470efdc1b0e5629ca956cb6dfa5a88b9e90d196'
        answers=json.loads((review.DOCS/'stop-unseen-blind.json').read_bytes())
        report=json.loads((review.DOCS/'stop-unseen-score.json').read_bytes())
        self.assertEqual(unseen.score(answers,key),report)
        self.assertEqual(report['same_text'],0)
        self.assertEqual(report['agreed_wrong'],3)
        self.assertEqual(report['direct']['missed'],0)
        self.assertEqual(report['direct']['false_stop'],3)

    def test_new_run(self):
        from tools.studio_curves import ROOT,paired,visits,reproduce
        report=json.loads((review.DOCS/'stop-run.json').read_bytes())
        raw=(ROOT/'runs/studio'/(report['record']+'.json')).read_bytes()
        self.assertEqual(reader.sha(raw),report['sha256'])
        run=json.loads(raw)
        review.studies.verify_run(run)
        self.assertEqual(reproduce(run),report['replay'])
        self.assertEqual(paired([visits(run)]),report['summary'])
        stops=[e['session']['stop_policy'] for b in run['branches'] for e in b['episodes'] if e['frames']]
        self.assertEqual(stops,[3]*14)
