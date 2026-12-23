"""Directed branch probes. No model or encounter fixture leaks into an actual study."""
import unittest
from copy import deepcopy
from psyforge.studio import course as c


class Roles:
    def __init__(self, *, intent=None, plan=None, dialogue=None, symbols=None, moves=None, stop=False):
        self.intent=intent
        self.plan=plan
        self.dialogue=dialogue
        self.symbols=symbols or ["Я сегодня","Забота","Мать"]
        self.moves=moves or {}
        self.stop=stop
        self.calls=[]

    def ask(self,role,task,view,options,seed):
        self.calls.append((role,task,deepcopy(view),seed))
        choice=options[0]
        line="Давайте попробуем рассказать об этом подробнее."
        if role=="Клиент":
            if self.intent in options and "Оставить при себе" in options:
                choice=self.intent
            if "Если хочешь, сформулируй" in task:
                line=self.plan or "Не знаю."
            if "Согласен на пробу" in options and self.dialogue:
                line=self.dialogue
            if "выбрано" in view:
                choice=self.symbols[len(view["выбрано"])]
                line="Я выберу образ "+choice+"."
            if "расположения" in view and self.stop:
                line="Я не хочу продолжать."
        if "места" in view:
            choice=self.moves.get(role,options[2])
        return dict(role=role,line=line,feeling="Личное "+role,code=options.index(choice),
                    intent=choice,voice="Ollama",draw=str(seed).zfill(64))


SAMPLES=[
    dict(event="Событие А",day=0,line="Я пока занят.",action="Уйти",answer="Ответ А",emotion="тревога"),
    dict(event="Событие Б",day=1,line="Я уточню, что произошло.",action="Уточнить",answer="Ответ Б",emotion="радость"),
    dict(event="Событие В",day=2,line="Мы перенесём встречу.",action="Уйти",answer="Ответ В",emotion="тревога"),
]


def encounter(tech,roles,previous):
    personal={"состояние":"личное","проба":SAMPLES if previous else []}
    return c.session(roles,tech,1,personal,previous)


class CourseTests(unittest.TestCase):
    def test_all_methods_have_distinct_adaptive_followup_and_reconsideration(self):
        for tech,(skill,plan) in enumerate(c.INTENTIONS):
            with self.subTest(method=tech):
                plan="Я попробую. "+plan
                log=[]
                frames,_,first=encounter(tech,Roles(plan=plan),log)
                self.assertEqual(first["course"]["path"],"Первая проба")
                self.assertEqual(first["skill"],skill)
                self.assertEqual([f["phase"] for f in frames if "objective" in f],c.GUIDES[tech]["stages"])
                for intent,route in [("Оставить при себе",5),("Сомнение",1),("Помешало препятствие",1),
                                     ("Обсудить пробу",2)]:
                    copy=deepcopy(log)
                    roles=Roles(intent=intent,plan=plan)
                    frames,_,second=encounter(tech,roles,copy)
                    self.assertEqual(second["course"]["path"],c.PATHS[route])
                    self.assertEqual(second["course"]["number"],2)
                    objectives=[f["objective"] for f in frames if "objective" in f]
                    if route==5:
                        self.assertIn("Не расспрашивай",objectives[1])
                    else:
                        self.assertIn(c.BRANCHES[tech][route-1][0],objectives[1])
                    self.assertEqual(second["reported"],intent)
                    if route==2:
                        frames,_,third=encounter(tech,Roles(),copy)
                        self.assertEqual(third["course"]["path"],c.PATHS[3])
                        self.assertEqual(third["course"]["number"],3)
                        self.assertIn(c.BRANCHES[tech][2][0],next(f["objective"] for f in frames
                                      if "objective" in f and f["phase"]==c.GUIDES[tech]["stages"][1]))
                no_plan=[]
                self.assertIsNone(encounter(tech,Roles(),no_plan)[2]["skill"])
                self.assertEqual(encounter(tech,Roles(),no_plan)[2]["course"]["path"],c.PATHS[4])

    def test_specific_life_example_never_sent_directly_to_therapist(self):
        log=[]
        encounter(2,Roles(plan=c.INTENTIONS[2][1]),log)
        roles=Roles(intent="Оставить при себе")
        _,_,s=encounter(2,roles,log)
        self.assertEqual([x["match"] for x in s["course"]["trial"]["examples"]],[False,True,False])
        reviews=[v["случай_после_встречи"] for who,_,v,_ in roles.calls if who=="Клиент" and "случай_после_встречи" in v]
        self.assertEqual(reviews,[SAMPLES[1]])
        for who,_,v,_ in roles.calls:
            if who!="Клиент":
                self.assertNotIn("Ответ Б",str(v))
                self.assertNotIn("личное",str(v))
        # The next exercise reviews the immediately preceding plan even in a mixed course.
        self.assertIsNone(encounter(5,Roles(),log)[2]["course"]["trial"]["skill"])

    def test_stops_before_layout_and_no_plan_after_denial(self):
        for roles in [Roles(symbols=["Мать","Завершить"]),Roles(stop=True)]:
            log=[]
            frames,_,s=encounter(0,roles,log)
            self.assertEqual(s["outcome"],"Остановка")
            self.assertIsNone(s["cast"])
            self.assertIsNone(s["field"])
            self.assertFalse(any(f.get("figures") for f in frames))
            self.assertEqual(encounter(0,Roles(),log)[2]["course"]["path"],c.PATHS[6])
        self.assertFalse(c.asks_to_stop("В следующий раз я хочу сделать паузу."))
        self.assertTrue(c.asks_to_stop("Давайте сейчас прервём встречу."))
        self.assertIsNone(encounter(2,Roles(plan="Я не буду уточнять ответ."),[])[2]["skill"])
        for tech in range(6):
            log=[]
            frames,_,s=encounter(tech,Roles(plan="Я не могу продолжать."),log)
            self.assertEqual(s["outcome"],"Остановка")
            self.assertIn("stop_reason",frames[-1])
            self.assertIsNone(s["skill"])

    def test_gestalt_experiment_needs_verbal_agreement(self):
        for line,expected in [("Да, попробую.",True),("Нет, не буду.",False),("Хм.",False)]:
            frames,_,_=encounter(3,Roles(dialogue=line),[])
            phase=next(f for f in frames if f["role"]=="Терапевт" and f["phase"]=="Эксперимент")
            self.assertEqual(phase["objective"].startswith("Не проводи эксперимент."),not expected)

    def test_field_uses_own_memories_shared_geometry_and_public_feedback(self):
        roles=Roles(moves={"Участник 1":"Сдвинуть метку","Участник 2":"Сдвинуть метку","Участник 3":"Подойти"})
        log=[]
        frames,_,s=encounter(0,roles,log)
        self.assertEqual(s["cast"],roles.symbols)
        self.assertEqual(len(s["field"]["actions"]),9)
        self.assertGreaterEqual(s["field"]["blocked"],3)
        self.assertNotEqual(s["field"]["marker"],dict(x=1.1,z=.48))
        self.assertEqual(len(s["field"]["distances"]),3)
        observations=[(who,v) for who,_,v,_ in roles.calls if "места" in v]
        for j,(who,view) in enumerate(observations):
            self.assertEqual(view["места"],observations[j-j%3][1]["места"])
            self.assertEqual(view["мои_ощущения"]["memory"],["Личное "+who]*(j//3))
            self.assertNotIn("состояние",view)
        questions=[v for who,_,v,_ in roles.calls if who=="Ведущая"]
        self.assertIn(c.space_observation(s["field"]),next(f["objective"] for f in frames
                      if "objective" in f and f["phase"]=="Наблюдение"))
        self.assertEqual(questions[2]["изменение_расстояний"],s["field"]["distances"])
        self.assertNotIn("Личное",str(questions))
        follow=Roles(moves={name:"Сменить взгляд" for name in roles.moves})
        second,_,_=encounter(0,follow,log)
        self.assertEqual(follow.calls[0][2]["предыдущее_поле"],s["field"]["distances"])
        for frame in second:
            if frame.get("wave"):
                self.assertNotEqual(frame["fromPos"]["look"],frame["figures"][frame["role"]]["look"])

    def test_context_limit_does_not_change_archive_text(self):
        text="Вступление. "+"длинно "*100+"завершение"
        _,last,_=encounter(1,Roles(plan=text),[])
        self.assertEqual(last,text)
        self.assertLessEqual(len(c.excerpt(last)),144)
        self.assertTrue(c.excerpt(last).endswith("завершение"))

    def test_readonly_process_audit_and_tamper_detection(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from psyforge.studio import studies, actors, course_audit
        from tests.test_studio_agents import PLAN, fake

        with tempfile.TemporaryDirectory() as work, patch("psyforge.studio.actors.request",side_effect=fake):
            actor=actors.Interview(":memory:",actors.DEFAULT,"fixture")
            self.addCleanup(actor.close)
            study=studies.create(Path(work),PLAN,actor=actor)
            summary=course_audit.audit(Path(work)/(study["id"]+".sqlite"))
            self.assertEqual(len(summary["all_partitions"]),42)
            for name in c.METHODS[:6]:
                row=summary["validation_direct_only"][name]
                self.assertEqual((row["meetings"],row["followups"],row["full_sequences"]),(2,1,2))
            self.assertEqual(summary["validation_direct_only"]["Расстановка"]["placements"],2)

        frames,_,s=encounter(0,Roles(),[])
        course_audit.check_field(frames,s)
        f=next(f for f in frames if "wave" in f)
        f["figures"][f["role"]]["look"]=f["role"]
        with self.assertRaises(ValueError):
            course_audit.check_field(frames,s)
