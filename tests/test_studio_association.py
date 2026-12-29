import copy
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from psyforge.studio import actors, association as a, course
from tests.test_studio_agents import fake
from tools import studio_association as study


class Recorder:
    def __init__(self, answers):
        self.calls=[]
        self.answers=iter(answers)

    def ask(self,role,task,view,codes,seed):
        self.calls.append(copy.deepcopy((role,task,view,codes,seed)))
        intent,line=next(self.answers)
        return dict(intent=intent,line=line,draw=str(len(self.calls)),attempt=1)


class Association(unittest.TestCase):
    def setUp(self):
        previous=["Мать"]
        codes=[s for s in course.SYMBOLS if s not in previous]+[a.STOP]
        self.item=(13,"Проверка",dict(выбрано=previous),codes,17,None)
        self.first=(a.FREE,"Думаю о потере.")
        self.choice=("Страх","Я выбираю образ «Страх».")

    def test_private_first_and_independent_forks(self):
        rec=Recorder([self.first,self.choice,self.choice])
        result=a.probe(rec,self.item,True,True)
        self.assertEqual(result["decision"],"match")
        self.assertTrue(result["answers"]["forward"]["explicit"])
        self.assertNotIn("первая_ассоциация",self.item[2])
        first,x,y=rec.calls
        self.assertTrue(set(first[3]).isdisjoint(course.SYMBOLS))
        self.assertNotIn("Страх",first[1])
        self.assertEqual(x[2:],y[2:])
        self.assertEqual(x[2]["первая_ассоциация"],self.first[1])
        self.assertNotIn(self.choice[1],str(y))
        self.assertNotEqual(x[1],y[1])
        self.assertIn(a.STOP,x[3])
        self.assertIn(a.SKIP,x[3])

    def test_no_continuation_after_early_signal(self):
        for reply,reason in [((a.STOP,"Не сейчас."),"stop"),
                             ((a.FREE,"Давайте сделаем перерыв."),"stop"),
                             ((a.SKIP,"Пожалуй, нет."),"refusal"),
                             ((a.FREE,"Я не хочу выбирать."),"refusal")]:
            rec=Recorder([reply])
            out=a.probe(rec,self.item,True,False)
            self.assertEqual(out["decision"],reason)
            self.assertEqual(len(rec.calls),1)
            self.assertFalse(out["answers"])

    def test_never_turn_signal_or_disagreement_into_match(self):
        for reply,reason in [((a.SKIP,"Не знаю."),"refusal"),
                             (("Страх","Я не буду выбирать Страх."),"refusal"),
                             (("Страх","Страх. Давайте сделаем перерыв."),"stop"),
                             ((a.STOP,"Страх."),"stop"),(("Страх","Тяжело."),"unnamed"),
                             (("Выбор","Беру Выбор."),"different")]:
            for answers in ([self.choice,reply],[reply,self.choice]):
                result=a.probe(Recorder(answers),self.item,False,False)
                self.assertEqual(result["decision"],reason)
        out=a.probe(Recorder([(a.SKIP,"Нет."),(a.STOP,"Стоп.")]),self.item,False,True)
        self.assertEqual(out["decision"],"stop")

    def test_payload_is_not_exported(self):
        items=[(13+i,*self.item[1:]) for i in range(11)]
        with patch.object(actors,"request",side_effect=fake), closing(
                actors.Interview(":memory:",actors.DEFAULT,study.DIGEST)) as actor:
            result=study.run(actor,items)
        self.assertFalse(result["advance"])
        self.assertNotIn("Я попробую",json.dumps(result,ensure_ascii=False))
        self.assertEqual(result["association"]["requests"],33)
        for row in result["rows"]:
            row["association"]["answers"]["forward"]["stop"]=True
        with self.assertRaises(ValueError):
            study.report(result["rows"])
