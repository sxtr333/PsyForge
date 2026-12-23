import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import studio_review, studio_panel
from psyforge.studio import blind, studies
from tests.test_studio_agents import fake


class ReviewTests(unittest.TestCase):
    def test_blind_filter(self):
        class Reply:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self): return b'{"response":"{\\"code\\":0}"}'
        table={"id":dict(event="Отец уходит",line="Когда вернёшься?",branch=6,episode=4,action="Уточнить")}
        with patch("tools.studio_review.urlopen",return_value=Reply()) as api:
            answers=studio_review.classify(table)
        prompt=json.loads(json.loads(api.call_args.args[0].data)["prompt"])
        self.assertEqual(set(prompt),{"коды","ситуация","реплика"})
        self.assertEqual(answers,{"id":"Уточнить"})
        self.assertIsNone(studio_review.compare(table,answers)["kappa"])
        with self.assertRaises(ValueError):
            studio_review.compare(table,{})

    def test_resume_and_reveal(self):
        with tempfile.TemporaryDirectory() as tmp, patch("tools.studio_panel.models",return_value=dict.fromkeys(studio_panel.MODELS,"stamp")), patch("psyforge.studio.actors.request",side_effect=fake) as send:
            folder=Path(tmp)
            key=studio_panel.predict(blind.EXAMPLE,folder,draws=1)
            send.reset_mock()
            self.assertEqual(key,studio_panel.predict(blind.EXAMPLE,folder,draws=1,resume=True))
            send.assert_not_called()
            comparison=studio_panel.compare(folder,key,blind.LABELS)
            self.assertTrue(comparison["example"])
            self.assertEqual(len(comparison["results"]),6)
            self.assertFalse(comparison["external_validation"])
            other=[dict(r,action="Уйти") for r in blind.LABELS]
            with self.assertRaises(ValueError):
                studio_panel.compare(folder,key,other)
            path=folder/(key+".json")
            path.write_bytes(path.read_bytes()+b" ")
            with self.assertRaises(ValueError):
                studio_panel.compare(folder,key,blind.LABELS)

    def test_input_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            sample=dict(case="sample",predictions=[],variant=1)
            stamp=blind.seal(folder,sample)
            self.assertIsNone(studio_panel.saved_forecast(folder,dict(variant=0)))
            self.assertEqual(studio_panel.saved_forecast(folder,dict(variant=1)),sample)
            (folder/(stamp+".json")).write_bytes(studies.raw(sample)+b" ")
            self.assertIsNone(studio_panel.saved_forecast(folder,dict(variant=1)))
