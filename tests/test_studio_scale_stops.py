from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from psyforge.studio import actors, mind
from tests.test_studio_agents import fake
from tools import studio_scale_stops as stops


class ScaleStops(unittest.TestCase):
    def test_mentioned_option(self):
        self.assertTrue(stops.quoted_option("Это «Выбор».", ["Выбор"]))
        self.assertFalse(stops.quoted_option("Это «Выбор».", ["Гнев", "Завершить"]))
        self.assertFalse(stops.quoted_option("Трудный выбор.", ["Выбор"]))

    def test_snapshot(self):
        def answer(payload):
            if "prompt" in payload:
                q = json.loads(payload["prompt"])
                previous = q["известно"].get("выбрано")
                if previous:
                    return dict(response=json.dumps(dict(line=f"Выбираю «{previous[0]}».",
                                                         mood="интерес",code="Завершить")))
            return fake(payload)
        class Enough(Exception):
            pass
        def observe(event):
            if event.get("day") == 3:
                raise Enough()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.sqlite"
            with closing(actors.Interview(path,actors.DEFAULT,stops.DIGEST,observe)) as actor, \
                    patch.object(actors, "request", side_effect=answer), self.assertRaises(Enough):
                mind.matched_lives(actor,92600,44,baseline=2,followup=6,cadence=1)
            with patch.object(actors,"request",side_effect=AssertionError):
                data=stops.audit(path)
                self.assertEqual(data["counts"]["client_code"],1)
                self.assertEqual(data["generated"],0)
                self.assertEqual(data["quoted_option_with_stop_code"],
                                 [dict(method=0,episode=3,frame=6,previously_selected=True,offered=False)])
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute("DELETE FROM choices WHERE rowid=2")
                with self.assertRaisesRegex(ValueError,"пропуска"):
                    stops.audit(path)
