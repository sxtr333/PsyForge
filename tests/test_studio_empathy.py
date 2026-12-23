from copy import deepcopy
import json
import unittest
from unittest.mock import patch
from psyforge.studio import actors,course,empathy,plan_check,studies,mind
from tests.test_studio_courses import Roles,encounter
from tests.test_studio_agents import fake


class Empathy(unittest.TestCase):
    def test_isolation(self):
        def simulate(cast,secret):
            role=Roles(moves={'Участник 1':'Подойти','Участник 2':'Сменить взгляд','Участник 3':'Отойти'})
            frames=[]
            course.movement(role,course.stage(cast,0),42,[('Клиент',secret)],frames.append)
            prompts=actors.canonical(role.calls)
            for value in [*cast,secret,'вслух','Энди']:
                self.assertNotIn(value,prompts)
            return prompts,[f['empathy'] for f in frames]
        first=simulate(['Мать','Брат','Забота'],'Ключ-190')
        self.assertEqual(first,simulate(['Отец','Сосед','Выбор'],'Ключ-200'))
        self.assertEqual(len(first[1]),9)
        self.assertTrue(all(x['signals']['motion']==0 for x in first[1][:3]))
        self.assertEqual({x['signals']['motion'] for x in first[1][3:6]},{0,1}) # blocked retreat is not observed)

    def test_no_coordinates_without_channels(self):
        scene=course.stage(['A','B','C'],2)
        names=empathy.aliases(scene)
        a=empathy.observe(scene,names,'A',None,{},())
        b=empathy.observe(course.stage(['A','B','C'],3),names,'A',None,{'B':'Отойти'},())
        self.assertEqual(a,b)
        with self.assertRaises(ValueError):
            empathy.view(a,{},scene=scene,names=names,marker={'x':0,'z':0})

    def test_fear_and_future(self):
        for i,(_,example) in enumerate(course.INTENTIONS):
            self.assertTrue(plan_check.assess(i,example)['evidence'])
            for line in ['Я боюсь, что меня подведут.','Он собирается уйти.',
                         'Он сказал: «'+example+'»','Я не буду этого делать.']:
                self.assertIsNone(plan_check.assess(i,line)['evidence'])
        for tech,line in [(0,'Я боюсь, что не смогу остановиться.'),(1,'Я проверю почту. Я жду подвоха.'),
                          (2,'Я уточню?'),(3,'Плечи напряжены.'),(4,'Мне нужна защита.'),(5,'Я не выдохну.')]:
            log=[]
            frames,_,s=encounter(tech,Roles(plan=line),log)
            self.assertIsNone(s['skill'])
            self.assertIsNone(encounter(tech,Roles(),log)[2]['course']['trial']['skill'])

    def test_no_forged_assessment_or_wave(self):
        with patch.object(actors,'request',side_effect=fake):
            actor=actors.Interview(':memory:',actors.DEFAULT,'fake')
            self.addCleanup(actor.close)
            r=mind.matched_lives(actor,73100,3,followup=1)
            studies.verify_run(r)
            e=r['branches'][0]['episodes'][0]
            self.assertEqual(e['session']['skill'],'pause')
            self.assertEqual(e['plans'][0]['line'],e['frames'][-1]['line'])
            e['session']['assessment']['evidence']='подмена'
            with self.assertRaises(ValueError):
                studies.verify_run(r)
            e['session']['assessment']=plan_check.assess(0,e['frames'][-1]['line'])
            next(f for f in e['frames'] if f.get('wave'))['empathy']['state']['contact']=999
            with self.assertRaises(ValueError):
                studies.verify_run(r)
