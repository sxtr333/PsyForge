from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from psyforge.studio import actors, mind
from tests.test_studio_agents import fake
from tools import studio_symbols as trial


class Symbols(unittest.TestCase):
    def test_literal_and_code(self):
        def classify(line, code):
            return trial.classify(dict(line=line, intent=code, draw="x",attempt=1),
                                  ["Мать"],["Вина","Завершить"])
        response = classify("Вспомнил про «Мать».", "Завершить")
        self.assertTrue(response["previous_with_end"] and response["stopped"])
        self.assertFalse(classify("Невинная повинность.", "Вина")["named_choice"])
        self.assertTrue(classify("Беру образ «Вина».", "Вина")["named_choice"])
        self.assertTrue(classify("Давайте сделаем перерыв.", "Вина")["text_stop"])

    def test_no_future_and_no_model_during_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"source.sqlite"
            cache=Path(tmp)/"paired.sqlite"
            class Done(Exception):
                pass
            def event(e):
                if e.get("day") == 14:
                    raise Done()
            with patch.object(actors,"request",side_effect=fake), closing(
                    actors.Interview(source,actors.DEFAULT,trial.DIGEST,event)) as actor:
                with self.assertRaises(Done):
                    mind.matched_lives(actor,92600,44,baseline=2,followup=6,cadence=1)
            before=source.read_bytes()
            requests=[]
            def capture(payload):
                if "prompt" in payload:
                    requests.append(json.loads(payload["prompt"]))
                return fake(payload)
            with patch.object(trial,"models",return_value={actors.DEFAULT:trial.DIGEST}), \
                    patch.object(actors,"request",side_effect=capture):
                result=trial.probe(source,"early",cache,True)
            self.assertEqual(result["pairs"],24)
            self.assertEqual(len(requests),48)
            for i in range(24):
                a,b=requests[2*i:2*i+2]
                prompt_a,prompt_b=a.pop("задача"),b.pop("задача")
                self.assertEqual(a,b)
                self.assertEqual("Уже выбраны" in prompt_a,bool(i%2))
                self.assertNotEqual(prompt_a,prompt_b)
            self.assertEqual(source.read_bytes(),before)
            with patch.object(actors,"request",side_effect=AssertionError):
                self.assertEqual(result,trial.probe(source,"early",cache))
                with self.assertRaises(ValueError):
                    trial.probe(source,"late",cache)
                with self.assertRaises(ValueError):
                    trial.probe(source,"early",source)
                with closing(sqlite3.connect(cache)) as db, db:
                    db.execute("UPDATE choices SET stamp='invalid'")
                with self.assertRaises(ValueError):
                    trial.probe(source,"early",cache)
