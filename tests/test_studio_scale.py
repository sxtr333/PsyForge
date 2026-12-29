import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_studio_agents import fake
from tools import studio_scale as scale


class Scale(unittest.TestCase):
    def test_stop_includes_facilitator(self):
        for outcome in ("Остановка ведущим", "Остановка", "План"):
            self.assertEqual(scale.stopped(dict(session=dict(outcome=outcome))), outcome != "План")

    def test_pause_before_work(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(scale, "models", return_value={
                scale.actors.DEFAULT:scale.DIGEST}):
            root = Path(folder)
            (root/"PAUSE").touch()
            self.assertEqual(scale.work(root, 15, lambda:False)["saved_answers"], 0)
            self.assertFalse((root/"jobs").exists())
            self.assertEqual(scale.json.loads((root/"last-stop.json").read_text())["reason"],"PAUSE")
            self.assertEqual(scale.work(root, 15, lambda:"SIGTERM")["stop_reason"],"SIGTERM")

    def test_plan(self):
        seeds = [scale.plan(i)["seed"]+j for i in range(scale.BLOCKS) for j in (0,1)]
        self.assertEqual(seeds, list(range(92600,92664)))

    def test_block_and_restart(self):
        class TestInterview(scale.actors.Interview):
            def __init__(self, *args):
                super().__init__(*args)
                # Only this disposable synthetic fixture omits a disk flush per answer.
                self.db.execute("PRAGMA synchronous=OFF")

        with patch.object(scale.jobs, "Interview", TestInterview), tempfile.TemporaryDirectory() as folder, patch.object(scale, "models", return_value={
                scale.actors.DEFAULT:scale.DIGEST}), patch.object(scale.actors, "request", side_effect=fake), \
                patch.object(scale, "BLOCKS", 1):
            root = Path(folder)
            status = scale.work(root, 120, lambda: False)
            self.assertEqual((status["lives"], status["meetings"]), (16, 504))
            self.assertEqual((status["neutral_lives"], status["neutral_meetings"]), (8, 252))
            self.assertFalse(status["complete"])
            self.assertEqual(status["non_stopped"] + status["stops"], 504)
            for row in status["validation_demands_delta_per_100"].values():
                self.assertEqual(row["n"], 1)
                self.assertIsNone(row["bounds"])
            with patch.object(scale.actors, "request", side_effect=AssertionError):
                self.assertEqual(scale.inspect(root), status)
            job = next((root/"jobs").glob("*.json"))
            job.write_text(job.read_text().replace("92600","92602"))
            with self.assertRaises(ValueError):
                scale.inspect(root)
