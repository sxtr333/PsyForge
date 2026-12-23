from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from psyforge.pf4.lab_data import _legacy_note_issue, build_lab_data
from psyforge.pf4.paths import PF4_ROOT


class LabDataTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "run"
        self.root.mkdir()

    def write(self, name: str, data) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def index(self, *experiments: dict, **fields) -> Path:
        return self.write("index.json", {"schema": "pf4-index-v1", "experiments": experiments, **fields})

    def reference(self) -> dict:
        demo = PF4_ROOT / "demo"
        ref = self.root / "reference"
        ref.mkdir()
        for path in (demo / "summary.json", *demo.glob("scene-*.json")):
            shutil.copyfile(path, ref / path.name)
        return {"id": "REF-v1", "origin": "reference", "protocol_version": "REF-v1"}

    def local(self) -> dict:
        return {"id": "LOCAL-v1", "origin": "ollama", "protocol_version": "local-pilot-v1",
                "model_digest": "saved-digest", "seeds": [47001, 47002]}

    def test_reference_full_series_and_recorded_pairs(self):
        index = self.index(
            self.reference(), run_id="recorded-run", status="REF_PASS", default_experiment="unknown",
            avatar={"id": "untrusted index avatar"}, subject={"id": "untrusted index subject"},
            observed_p01={"id": "untrusted index observation"}, warnings=["native warning"],
        )
        snapshot = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        data = build_lab_data(index)
        self.assertEqual((data["schema"], data["run_id"], data["status"]), ("pf4-lab-v1", "recorded-run", "REF_PASS"))
        for key, path in (("roman", "case/avatar.json"), ("published", "case/entry.json"),
                          ("observed", "research/observed.json")):
            self.assertEqual(data[key], json.loads((PF4_ROOT / path).read_text(encoding="utf-8")))
        self.assertEqual(data["warnings"], ["native warning"])
        self.assertEqual(data["default_experiment"], "REF-v1")
        ref, = data["experiments"]
        metrics = ref["metrics"]
        series = ref["series"]
        self.assertEqual(series["weeks"], list(range(1, 17)))
        self.assertEqual(series["strategies"], metrics["strategies"])
        self.assertEqual(len(series["strategies"]), 7)
        self.assertEqual(series["arms"], {"C": "control", "A": metrics["a"], "B": metrics["b"]})
        self.assertEqual([world["id"] for world in series["worlds"]], ["base", "fast", "placebo", "no_memory"])
        self.assertEqual(len(ref["episodes"]), 4 * 16 * 3)
        seed = metrics["examples"][0]["seed"]
        c, a, b = ref["episodes"][:3]
        self.assertEqual((c["seed"], c["arm"], c["valid"], c["missing_reason"]), (seed, "C", False, "not_recorded"))
        self.assertIsNone(c["scene_ref"])
        self.assertIsNone(c["response_text"])
        self.assertEqual((a["arm"], b["arm"]), ("A", "B"))
        self.assertEqual(a["response_text"], metrics["examples"][0]["days"][0]["A"]["line"])
        self.assertEqual(b["scene_ref"], f"reference/scene-{seed}.json")
        self.assertEqual((b["frame_from"], b["frame_to"]), (0, 1))
        self.assertEqual(len(ref["scenes"]), 4)
        self.assertEqual(ref["scenes"][0]["arms"], ["A", "B"])
        self.assertEqual(json.loads(json.dumps(data, allow_nan=False)), data)
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, snapshot)

    def test_local_partial_preserves_recorded_turns_and_separate_counts(self):
        self.write("local/plan.json", {"seeds": [47001, 47002], "limit": 96, "deck": {"47001": [0]}})
        self.write("local/progress.json", {"attempted": 1, "valid": 0, "state": "PARTIAL", "reserved": 3})
        self.write("local/results.json", [{"seed": 47001, "valid": False, "scores": {"C": None}}])
        turns = self.root / "local/turns.jsonl"
        rows = [
            {"seed": 47001, "week": 1, "arm": "C", "event_id": 0, "call": 1, "match": 1,
             "response": {"action": "listen", "line": "Продолжай.", "note": "Слушаю."}},
            {"seed": 47001, "week": 1, "arm": "A", "event_id": 0, "call": 2, "match": None,
             "raw": "<script>unvalidated</script>", "error": "ValueError"},
        ]
        turns.write_bytes("\n".join(map(json.dumps, rows)).encode("utf-8") + b'\n{"torn_utf8":"\xd0')
        index = self.index(self.local(), default_experiment="LOCAL-v1", status="LOCAL_PARTIAL")
        data = build_lab_data(index)
        exp, = data["experiments"]
        self.assertEqual(data["default_experiment"], "LOCAL-v1")
        self.assertEqual(exp["model_digest"], "saved-digest")
        self.assertEqual(exp["counters"], dict(attempted=1, valid=0, failed=1, state="PARTIAL", reserved=3,
                                               limit=96, planned=2, logged=2, invalid_turns=1))
        self.assertEqual(exp["scenes"], [])
        self.assertEqual(len(exp["episodes"]), 2 * 8 * 3)
        c, a, b = exp["episodes"][:3]
        self.assertEqual((c["arm"], c["partner"], c["response_text"], c["key_after_response"], c["match"]),
                         ("C", "Мама", "Продолжай.", "listen", 1))
        self.assertEqual((a["arm"], a["valid"], a["missing_reason"]), ("A", False, "ValueError"))
        self.assertIsNone(a["response_text"])
        self.assertIsNone(a["key_after_response"])
        self.assertEqual(b["missing_reason"], "not_recorded")
        self.assertEqual(b["prompt_visible"], c["prompt_visible"])
        self.assertNotIn("<script>", json.dumps(data))
        desktop = build_lab_data(index, rejection_diagnostics=True)
        accepted, rejected, missing = desktop["experiments"][0]["episodes"][:3]
        self.assertNotIn("raw", accepted)
        self.assertEqual(rejected, {**a, "raw": rows[1]["raw"]})
        self.assertNotIn("raw", missing)
        self.assertTrue(any("turns.jsonl:3" in warning for warning in data["warnings"]))
        self.assertTrue(any("3 reserved calls, 2" in warning for warning in data["warnings"]))

    def test_legacy_note_diagnosis_is_content_only(self):
        for step, line, note, expected in (
            (2, "Уточним время.", "", "note_missing"),
            (6, "Уточним время.", "Уточняю.", "note_extra"),
            (2, " ", "Уточняю.", "line_empty"),
            (2, "Уточним время.", "Уточняю.", None),
            (6, "Уточним время.", "", None),
        ):
            with self.subTest(step=step, note=note, line=line):
                raw = json.dumps({"action": "ask", "line": line, "note": note})
                self.assertEqual(_legacy_note_issue(raw, step), expected)
        self.assertIsNone(_legacy_note_issue('{"action":"bogus","line":"ok","note":""}', 2))
        self.assertIsNone(_legacy_note_issue('{"note":"","note":""}', 2))

    def test_scene_paths_require_containment_and_playable_frames(self):
        demo_scene = PF4_ROOT / "demo/scene-200000.json"
        good = "scenes/good.json"
        malformed = "scenes/bad.json"
        other_seed = "scenes/other-seed.json"
        outside = self.root.parent / "outside.json"
        outside.write_bytes(demo_scene.read_bytes())
        session = json.loads(demo_scene.read_text(encoding="utf-8"))
        self.write(malformed, {"seed": 200000, "roles": session["roles"], "branches": {"A": [], "B": []}})
        self.write(other_seed, {**session, "seed": 200001})
        self.write(good, session)
        (self.root / "scenes/escape.json").symlink_to(outside)
        refs = [good, malformed, other_seed, str(outside), "../outside.json", "scenes/escape.json",
                "scenes\\good.json"]
        records = [{"seed": 200000, "step": step, "arm": "A", "valid": True, "scene_ref": ref}
                   for step, ref in enumerate(refs, 1)]
        exp = {"id": "fixture", "origin": "fixture", "episodes": records,
               "artifacts": {"blocked": "scenes/escape.json"}}
        data = build_lab_data(self.index(exp))
        normalized, = data["experiments"]
        self.assertEqual([s["scene_ref"] for s in normalized["scenes"]], [good])
        self.assertEqual([r["scene_ref"] for r in normalized["episodes"]], [good] + [None] * (len(refs) - 1))
        self.assertIsNone(normalized["artifacts"]["blocked"])
        self.assertTrue(any("Invalid PF4 scene" in warning for warning in data["warnings"]))
        self.assertTrue(any("Unsafe RUN path" in warning for warning in data["warnings"]))

    def test_index_episode_cannot_replace_or_invent_ollama_replies(self):
        self.write("local/plan.json", {"seeds": [47002], "deck": {"47002": [2]}})
        turns = self.root / "local/turns.jsonl"
        turns.write_text(json.dumps({
            "seed": 47002, "week": 1, "arm": "A", "event_id": 2, "call": 1, "match": 0,
            "response": {"action": "defer", "line": "Записанный ответ.", "note": "Заметка."},
        }) + "\n", encoding="utf-8")
        altered = self.local()
        altered["episodes"] = [{"seed": 47002, "step": 1, "arm": arm, "valid": True,
                                "response_text": "Подмена из индекса", "action": "respect", "match": 1}
                               for arm in ("A", "B")]
        data = build_lab_data(self.index(altered))
        _, a, b = data["experiments"][0]["episodes"][:3]
        self.assertEqual((a["response_text"], a["action"], a["match"]), ("Записанный ответ.", "defer", 0))
        self.assertFalse(b["valid"])
        self.assertIsNone(b["response_text"])

    def test_native_control_scene_keeps_its_own_path_and_frames(self):
        scene = json.loads((PF4_ROOT / "demo/scene-200000.json").read_text(encoding="utf-8"))
        self.write("scenes/ab.json", scene)
        scene["branches"]["C"] = [dict(frame) for frame in scene["branches"]["A"]]
        scene["branches"]["C"][3]["line"] = "Контрольная реплика."
        self.write("scenes/abc.json", scene)
        data = build_lab_data(self.index({
            "id": "recorded", "origin": "fixture", "episodes": [
                {"seed": 200000, "step": 2, "arm": "A", "valid": True, "scene_ref": "scenes/ab.json"},
                {"seed": 200000, "step": 2, "arm": "C", "valid": True, "scene_ref": "scenes/abc.json",
                 "response_text": "Контрольная реплика."},
            ],
        }))
        exp, = data["experiments"]
        c, a = exp["episodes"]
        self.assertEqual((c["scene_ref"], a["scene_ref"]), ("scenes/abc.json", "scenes/ab.json"))
        self.assertEqual((c["frame_from"], c["frame_to"]), (2, 3))
        self.assertEqual(c["response_text"], "Контрольная реплика.")

    def test_packaged_reference_exposes_data_not_external_paths(self):
        exp = {"id": "REF-packaged", "origin": "reference", "protocol_version": "REF-v1",
               "artifacts": {"demo_html": str(PF4_ROOT / "demo/PsyForge_Lab.html")}}
        data = build_lab_data(self.index(exp, default_experiment="REF-v1"))
        ref, = data["experiments"]
        self.assertEqual(data["default_experiment"], "REF-packaged")
        self.assertEqual(len(ref["series"]["weeks"]), 16)
        self.assertEqual(ref["scenes"], [])
        self.assertTrue(all(row["scene_ref"] is None for row in ref["episodes"]))
        self.assertIsNone(ref["artifacts"]["demo_html"])

    def test_wrong_schema_and_invalid_json_fail_explicitly(self):
        with self.assertRaisesRegex(ValueError, "Unsupported PF4 index schema"):
            build_lab_data(self.index(schema="pf4-index-v0"))
        with self.assertRaisesRegex(ValueError, "experiments must be an array"):
            build_lab_data(self.write("index.json", {"schema": "pf4-index-v1", "experiments": {}}))
        with self.assertRaises(FileNotFoundError):
            build_lab_data(self.root / "missing.json")
