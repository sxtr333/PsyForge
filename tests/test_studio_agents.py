"""Studio 6 acceptance checks without Ollama or GPU. Fake roles never enter the user archive."""
import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from psyforge.studio import actors, course, studies, jobs, replay, blind
from psyforge.studio.mind import ACTIONS, EVENTS, matched_lives
from psyforge.studio.actors import DEFAULT

PLAN=dict(seed=77,repeats=1,count=4,variant=0,baseline=1,followup=1,cadence=1,
          window="после",order="adaptive",endpoint="strain")


def fake(payload):
    if 'prompt' not in payload:
        return {}
    prompt=json.loads(payload["prompt"])
    codes=prompt["действия"]
    view=prompt["известно"]
    code=codes[0]
    if codes==list(ACTIONS):
        code=codes[4 if view.get('что_я_сказал_на_встрече') else 0]
    return {"response":json.dumps(dict(line="Я попробую сделать паузу и уточнить, как вы.",mood="интерес",code=code))}


class AgentTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        patched=patch("psyforge.studio.actors.request",side_effect=fake)
        self.send=patched.start()
        self.addCleanup(patched.stop)
        self.worker=actors.Interview(self.root/"choices.db",DEFAULT,"testdigest")
        self.addCleanup(self.worker.close)

    def test_autonomous_and_matched(self):
        run=matched_lives(self.worker,44,6,baseline=1,followup=1,cadence=2)
        studies.verify_run(run)
        a,b=run["branches"][0]["episodes"],run["branches"][-1]["episodes"]
        self.assertEqual(a[0],b[0])
        self.assertNotEqual(a[1]["action"],b[1]["action"])
        self.assertEqual(a[3]["session"]["visit"],2)
        self.assertIn("прошлой",a[3]["session"]["review"])
        self.assertTrue(a[5]["reflections"])
        self.assertFalse(any(e["reflections"] for e in b))
        self.assertEqual(len(a[1]["session"]["cast"]),3)
        self.assertTrue(self.worker.reused)
        self.assertTrue(all(0<=v<=100 for e in a for v in e["after"].values()))

    def test_no_future_and_no_private_views(self):
        short=matched_lives(self.worker,22,2)
        long=matched_lives(self.worker,22,6)
        for a,b in zip(short["branches"],long["branches"]):
            self.assertEqual(a["episodes"],b["episodes"][:2])
        for call in self.send.call_args_list:
            payload=call.args[0]
            if "prompt" not in payload:
                continue
            prompt=json.loads(payload["prompt"])
            if prompt["роль"]!="Клиент":
                view=prompt["известно"]
                self.assertFalse(set(view)&{"убеждения","состояние","воспоминания","недавний_опыт","потребности","конфликт"})
                if "места" in view:
                    for p in view["места"].values():
                        self.assertEqual(set(p),{"x","z"})

    def test_control_and_retrieval(self):
        run=matched_lives(self.worker,90,42,baseline=3,followup=3,cadence=9,enable_transfer=False)
        studies.verify_run(run,True)
        es=run['branches'][0]['episodes']
        self.assertEqual(len(set(e["event"] for e in es[:37])),len(EVENTS))
        self.assertTrue(any(m["age"]>28 for e in es for m in e["memories"]))
        self.assertTrue(all(len(e["memories"])<=3 and not e["plans"] for e in es))
        for d,e in enumerate(es):
            for m in e["memories"]:
                self.assertLess(m["day"],d)
                self.assertEqual(m["response"],es[m["day"]]["answer"])

    def test_interruption_overrides_code(self):
        def stop(payload):
            data=fake(payload)
            if 'prompt' in payload and json.loads(payload['prompt'])['роль']=='Клиент':
                value=json.loads(data['response'])
                value["line"]="Давайте отложим это до следующей встречи."
                data["response"]=json.dumps(value)
            return data
        self.send.side_effect=stop
        r=matched_lives(self.worker,4,1)
        for b in r["branches"][:-1]:
            e=b["episodes"][0]
            self.assertEqual(e["session"]["outcome"],"Остановка")
            self.assertEqual(e["frames"][-1]["stop_reason"],"слова клиента")
            self.assertFalse(e["session"]["skill"])

    def test_second_turn_and_reconsideration(self):
        def counter(payload):
            data=fake(payload)
            if "prompt" in payload:
                p=json.loads(payload["prompt"])
                v=json.loads(data["response"])
                if "Возразить" in p["действия"] and "мой_ответ" not in p["известно"]:
                    v["code"]="Возразить"
                if "моя_реплика" in p["известно"]:
                    v["code"]="Отказаться"
                data["response"]=json.dumps(v)
            return data
        self.send.side_effect=counter
        run=matched_lives(self.worker,45,2,baseline=1)
        e=run["branches"][0]["episodes"][0]
        self.assertEqual([x["intent"] for x in e["exchange"]],["Уточнить","Возразить","Отказаться","Сотрудничать"])
        self.assertEqual(e["action"],"Уточнить")

    def test_study_roundtrip_without_network(self):
        r=studies.create(self.root,PLAN,actor=self.worker)
        self.assertEqual((r["totals"]["episodes"],r["totals"]["meetings"]),(96,42))
        self.assertEqual(len(r["candidate"]),2)
        self.assertTrue(r["unique_draws"]<r["totals"]["agent_lines"])
        self.send.reset_mock()
        with closing(studies.open_study(self.root,r["id"])) as db:
            stats=studies.integrity(db)
            self.assertTrue(stats["same_code"])
            proof=replay.reproduce(db)
            self.assertEqual(proof["replays"],r["totals"]["agent_lines"])
            self.assertEqual(proof["generated"],0)
            for part in studies.PARTS:
                self.assertEqual(len(list(studies.download(db,part,"csv"))),33)
        self.send.assert_not_called()

    def test_missing_draw_never_calls_model(self):
        self.worker.db=replay.Lookup(self.worker.db)
        try:
            with self.assertRaises(ValueError):
                self.worker.ask("Клиент","Ответь",{},ACTIONS,1234)
            self.send.assert_not_called()
        finally:
            self.worker.db=self.worker.db.db

    def test_bad_cache_and_malformed_answer(self):
        self.send.side_effect=lambda payload: {"response":"{}"}
        with self.assertRaises(ValueError):
            self.worker.ask("Мать","Ответь",{},ACTIONS,12)
        self.assertEqual(self.worker.created,0)
        self.send.side_effect=fake
        self.worker.ask("Мать","Ответь",{},ACTIONS,12)
        self.worker.db.execute("UPDATE choices SET body='{}'")
        with self.assertRaises(ValueError):
            self.worker.ask("Мать","Ответь",{},ACTIONS,12)
        self.assertIsNone(actors.clean("Тест <img/>"))

    def test_blind_alignment(self):
        forecast=blind.predict(blind.EXAMPLE,model=DEFAULT,model_digest="stamp",draws=2)
        self.assertEqual(forecast["options"],list(ACTIONS))
        self.assertEqual(len(forecast["predictions"][0]["frequencies"]),10)
        self.assertEqual(blind.score(forecast,blind.LABELS)["uniform"],.9)
        self.assertNotIn("actual",str(forecast))
        for call in self.send.call_args_list:
            if "prompt" in call.args[0]:
                self.assertEqual(json.loads(call.args[0]["prompt"])["роль"],"Клиент")

    def test_pause_resume_and_digest_lock(self):
        gate, entered=threading.Event(),threading.Event()
        def held(payload):
            if "prompt" in payload:
                entered.set()
                gate.wait(4)
            return fake(payload)
        self.send.side_effect=held
        versions={DEFAULT:"a"}
        q=jobs.Queue(self.root,lambda:versions)
        plan={k:v for k,v in PLAN.items() if k not in ("endpoint","window","order")}
        task=q.start(dict(plan,enable_transfer=True))
        self.assertTrue(entered.wait(4))
        with self.assertRaises(ValueError):
            q.start(PLAN,True)
        q.control(task["id"],"pause")
        gate.set()
        q.thread.join(6)
        self.assertEqual(q.get(task["id"])["state"],"paused")
        self.assertFalse(list(self.root.glob("*.json")))
        second=jobs.Queue(self.root,lambda:versions)
        versions[DEFAULT]="b"
        with self.assertRaises(ValueError):
            second.control(task["id"],"resume")
        versions[DEFAULT]="a"
        second.control(task["id"],"resume")
        second.thread.join(10)
        final=second.get(task["id"])
        self.assertEqual(final["state"],"done",final)
        self.assertTrue(final["reused"]>0)
        studies.verify_run(json.loads((self.root/(final["result"]+".json")).read_bytes()))
