"""Contract and opt-in native regression for Roman's saved story route."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import pf150_story_accept as story


class StoryAcceptanceTests(unittest.TestCase):
    def test_plan_opens_saved_fork_in_second_process_without_recreating_it(self):
        (create, reopen), base, fork = story.plan()
        self.assertIn({"op": "choose", "value": "StoryAction_agree"}, create[0])
        self.assertEqual(create[1]["consequences-e004"]["rooms"][0]["row"]["observation"],
                         create[1]["consequences-e004"]["rooms"][1]["row"]["observation"])
        self.assertNotEqual(base["events"][3]["decision"]["line"], fork["events"][3]["decision"]["line"])
        self.assertIn({"op": "open_saved", "value": fork["id"]}, reopen[0])
        self.assertNotIn({"op": "choose", "value": "StoryAction_agree"}, reopen[0])

    @unittest.skipUnless(os.environ.get("PF150_STORY_NATIVE_NEGATIVE") == "1", "opt-in native mutation")
    def test_preselected_saved_item_without_reselect_must_fail_reopen(self):
        original = story.native.make_probe_project
        mutations = {
            "saved.allow_reselect = true": "saved.allow_reselect = false",
            "saved.select(current)": "saved.select(1 if current < 0 else current)",
        }

        def preselected(temp: Path) -> Path:
            project = original(temp)
            main = project / story.native.MAIN.removeprefix("res://")
            source = main.read_text(encoding="utf-8")
            for old, new in mutations.items():
                self.assertEqual(source.count(old), 1)
                source = source.replace(old, new)
            main.write_text(source, encoding="utf-8")
            return project

        output = io.StringIO()
        runs, _, fork = story.plan()
        with tempfile.TemporaryDirectory(prefix="pf150-story-negative-") as work:
            temp = Path(work)
            with patch.object(story.native, "make_probe_project", preselected):
                with redirect_stdout(output), redirect_stderr(output):
                    passed = story.run_size(temp / "probe", "1152x720", 45, temp / "evidence", runs, fork)
            report = json.loads((temp / "evidence/story.json").read_text(encoding="utf-8"))
            log = (temp / "evidence/reopen.log").read_text(encoding="utf-8")
        self.assertFalse(passed, output.getvalue())
        self.assertEqual(report["status"], "FAIL")
        self.assertTrue(all(not row["errors"] for row in report["stages"]["create"]), output.getvalue())
        self.assertIn('PF150_SAVED_INPUT {"allow_reselect":false,"method":"native Return","selected_before":1,"target":1}',
                      log)
        self.assertIn("reopened-fork-e002: wrong canonical/fork experiment", output.getvalue())


if __name__ == "__main__":
    unittest.main()
