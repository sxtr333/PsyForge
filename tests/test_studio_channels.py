from pathlib import Path
import json
import unittest
from unittest.mock import patch
from tools import studio_empathy as study
from psyforge.studio import empathy,course,actors
from tests.test_studio_agents import fake


class Channels(unittest.TestCase):
    def test_isolation_on_serialized_model_input(self):
        def simulate(cast,secret):
            payloads=[]
            def collect(body):
                if 'prompt' in body:
                    payloads.append(actors.canonical(body))
                return fake(body)
            with patch.object(actors,'request',side_effect=collect):
                actor=actors.Interview(':memory:',actors.DEFAULT,'test')
                self.addCleanup(actor.close)
                frames=[]
                scene=course.stage(cast,2)
                course.movement(actor,scene,65,[('Клиент',secret)],frames.append)
                result=[f['draw'] for f in frames]
                self.assertEqual(len(result),len(payloads))
                for req in payloads:
                    prompt=json.loads(json.loads(req)['prompt'])
                    self.assertTrue(prompt['роль'].startswith('Участник '))
                    self.assertNotIn(secret,req)
                    for token in cast:
                        self.assertNotIn(token,req)
            return result,payloads
        self.assertEqual(simulate(['secret-A','secret-B','secret-C'],'case-7102'),
                         simulate(['person1','person2','person3'],'case-9448'))

    def test_same_observations_until_next_wave(self):
        scene=course.stage(['A','B','C'],2)
        names=empathy.aliases(scene)
        for act,sign in [('Подойти',1),('Стоять',0),('Отойти',-1)]:
            x=empathy.observe(scene,names,'A',None,{'B':act})
            self.assertEqual(x['signals']['motion'],sign)
            self.assertEqual(x['hypothesis']['alias'],names['B'])
        for arm,channels in study.VIEWS.items():
            for seed,scene,name,moves in study.scenarios():
                x,view=study.prompt(scene,name,moves,channels)
                self.assertEqual(set(x['signals']),set(channels))
                self.assertNotIn('места',view)
                self.assertNotIn('метка',view)
                if arm=='no_motion':
                    self.assertEqual(study.prompt(scene,name,{},channels),(x,view))
                if arm=='none':
                    self.assertEqual(x['state'],dict(contact=50,tension=35))

    def test_blind_omissions_are_not_hits(self):
        rows=[dict(target=i%3,guess=3,leak=i%3,conditions={k:dict(move='A',mood='B',tension=0)
                  for k in study.VIEWS}) for i in range(24)]
        result=study.comparisons(rows)
        self.assertEqual(result['blind']['abstain'],24)
        self.assertEqual(result['blind']['correct'],0)
        self.assertIsNone(result['blind']['precision'])
        self.assertEqual(result['leak']['accuracy'],1)
        self.assertEqual(result['null_hits']['mean'],0)

    def test_false_positive_and_no_event(self):
        self.assertEqual(study.metrics([]),dict(n=0))
        m=study.metrics([(.8,False),(.2,False),(.3,True)])
        self.assertEqual(m['matrix'],[[1,1],[1,0]])
        self.assertEqual(m['false_positive'],.5)
        self.assertEqual(m['sensitivity'],0)
        self.assertIsNone(study.metrics([(.2,False)])['sensitivity'])
