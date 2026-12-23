import json
import shutil
import tempfile
import unittest
from pathlib import Path

from psyforge.pf4.lab_launch import make_launch_data, write_packaged_index
from psyforge.pf4.paths import PF4_ROOT
from psyforge.pf4.pf150_story import StoryForkStore, fork_story


class PF150EntryTest(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.index = self.root / "index.json"
        write_packaged_index(self.index)

    def test_missing_local_does_not_hide_reference_or_create_record(self):
        absent = self.root / "absent-local"
        data = make_launch_data(self.index, local_v11=absent)
        self.assertEqual(data["default_experiment"], "REF-packaged")
        self.assertEqual(data["local_v11_warning"], "сохранённая запись не найдена")
        self.assertNotIn("LOCAL-v1.1", data["records"])
        self.assertFalse(absent.exists())

    def test_orphan_local_attempts_appear_as_diagnostic_gaps(self):
        orphan = self.root / "orphan"
        (orphan / "attempts").mkdir(parents=True)
        report = make_launch_data(self.index, local_v11=orphan)
        self.assertEqual(report["default_experiment"], "REF-packaged")
        self.assertIn("INVALID_PLAN", report["local_v11_warning"])
        local = next(exp for exp in report["experiments"] if exp["id"] == "LOCAL-v1.1")
        self.assertEqual(local["complete_triplets"], 0)
        self.assertTrue(all(ep["response_text"] is None for ep in local["episodes"]))
        self.assertTrue(all(not frame["line"] for record in report["records"][local["id"]].values()
                            for frames in record["branches"].values() for frame in frames))

    def test_story_restores_fork_metadata_without_counting_it_as_local(self):
        ghosts = self.root / "story-forks"
        store = StoryForkStore(ghosts)
        story = fork_story("A", 2, "agree")
        stored = store.save(story)
        saved = stored.read_bytes()
        data = make_launch_data(self.index, story_store=ghosts)
        self.assertEqual(data["default_experiment"], "REF-packaged")
        story_exp = next(exp for exp in data["experiments"] if exp["id"] == "STORY")
        self.assertEqual(story_exp["origin"], "story")
        self.assertEqual(story_exp["forks"][0]["id"], story["id"])
        self.assertTrue(all(ep["match"] is None for ep in story_exp["episodes"]))
        self.assertEqual(stored.read_bytes(), saved)

    def test_all_ref_scenes_missing_does_not_hide_independent_local_diagnostics(self):
        reference = self.root / "reference"
        reference.mkdir()
        shutil.copyfile(PF4_ROOT / "demo/summary.json", reference / "summary.json")
        self.index.write_text(json.dumps({
            "schema": "pf4-index-v1", "experiments": [
                {"id": "REF-v1", "origin": "reference", "protocol_version": "REF-v1"}
            ],
        }), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "повреждены сцены REF"):
            make_launch_data(self.index)

        orphan = self.root / "orphan"
        (orphan / "attempts").mkdir(parents=True)
        report = make_launch_data(self.index, local_v11=orphan)
        self.assertIn(200000, report["reference_unavailable"])
        self.assertEqual(report["default_experiment"], "LOCAL-v1.1")
        self.assertEqual(set(report["records"]), {"LOCAL-v1.1"})
        self.assertEqual(report["experiments"][0]["valid_calls"], 0)


if __name__ == "__main__":
    unittest.main()
