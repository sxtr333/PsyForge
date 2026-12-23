"""Regression tests for the offline PF4 Lab acceptance gate."""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from psyforge import app, godot
from psyforge.pf4.lab_data import build_lab_data
from psyforge.pf4.lab_launch import make_launch_data, write_packaged_index
from tools import pf45_smoke


class LabSmokeInputTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = self.root / "source RUN"
        self.run.mkdir()
        self.index = self.run / "index.json"
        self.doc = {
            "schema": "pf4-index-v1",
            "status": "REF_PASS",
            "experiments": [
                {"id": "REF-v1", "origin": "reference", "artifacts": {"report": "report.json"}}
            ],
        }
        (self.run / "report.json").write_text("{}", encoding="utf-8")
        self.write_index()

    def write_index(self) -> None:
        self.index.write_text(json.dumps(self.doc), encoding="utf-8")

    def test_existing_but_broken_index_is_not_a_pass(self) -> None:
        for content in (
            "not JSON\n",
            '{"schema":"pf4-index-v1","schema":"pf4-index-v1"}',
            '{"schema":"pf4-index-v0","status":"REF_PASS","experiments":[{}]}',
        ):
            with self.subTest(content=content):
                self.index.write_text(content, encoding="utf-8")
                with self.assertRaises(pf45_smoke.SmokeFailure):
                    pf45_smoke.inspect_index(self.run)

    def test_verify_case_cli_rejects_malformed_index(self) -> None:
        self.index.write_text("not JSON\n", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", "psyforge", "verify-case", "--run", str(self.run)],
            cwd=pf45_smoke.ROOT, capture_output=True, text=True, timeout=10,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("PF45 SMOKE FAIL", proc.stderr)
        self.assertNotIn("PF4 CASE OK", proc.stdout)

    def test_indexed_artifact_must_exist_within_run(self) -> None:
        outside = self.root / "outside.json"
        outside.write_text("{}", encoding="utf-8")
        (self.run / "link.json").symlink_to(outside)
        for rel in ("../outside.json", str(outside), "link.json", "missing.json"):
            with self.subTest(path=rel):
                self.doc["experiments"][0]["artifacts"]["report"] = rel
                self.write_index()
                with self.assertRaises(pf45_smoke.SmokeFailure):
                    pf45_smoke.inspect_index(self.run)

    def test_test_copy_is_independent_of_source_run(self) -> None:
        self.assertEqual(pf45_smoke.inspect_index(self.run), self.doc)
        before = self.index.read_bytes()
        scratch = self.root / "scratch"
        clone = pf45_smoke.copy_run(self.run, scratch)
        (clone / "index.json").write_text("invalid", encoding="utf-8")
        self.assertEqual(self.index.read_bytes(), before)

    def test_smoke_command_cannot_pass_on_old_launch_even_if_it_returns_zero(self) -> None:
        before = self.index.read_bytes()

        def fake_launch(run: Path, temp: Path, timeout: float) -> subprocess.CompletedProcess[str]:
            self.assertEqual(timeout, 25.0)
            self.assertEqual(run.parent, temp)
            self.assertNotEqual(run, self.run)
            (run / "index.json").write_text("modified only in scratch", encoding="utf-8")
            return subprocess.CompletedProcess([], 0, "PF4 CASE OK\n")

        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(pf45_smoke, "launch", side_effect=fake_launch):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(pf45_smoke.main(["--run", str(self.run)]), 1)
        self.assertIn("missing native", stderr.getvalue())
        self.assertNotIn("PF45 SMOKE OK", stdout.getvalue())
        self.assertEqual(self.index.read_bytes(), before)


class LabSmokeOutputTests(unittest.TestCase):
    report = {
        "experiment": "REF-v1",
        "seed": 200000,
        "step": 2,
        "frame_from": 2,
        "branches": ["C", "A", "B"],
        "roman": "Роман",
    }

    def output(self, **overrides) -> str:
        return "PF4_LAB_OK " + json.dumps({**self.report, **overrides}, ensure_ascii=False) + "\n"

    def test_old_verifier_pass_is_not_native_evidence(self) -> None:
        for output in ("", "PF4 CASE OK\n", "PF4_ROOM_OK divergence=1 steps=2\n", "PF4_LAB_OK\n"):
            with self.subTest(output=output), self.assertRaisesRegex(
                pf45_smoke.SmokeFailure, "missing native"
            ):
                pf45_smoke.check_native_output(subprocess.CompletedProcess([], 0, output))

    def test_native_evidence_ties_experiment_step_frame_and_branches(self) -> None:
        index = {"experiments": [{"id": "REF-v1"}]}
        proc = subprocess.CompletedProcess([], 0, self.output())
        self.assertEqual(pf45_smoke.check_native_output(proc, index=index), self.report)
        for override in (
            {"experiment": "invented"}, {"frame_from": 1},
            {"branches": ["A", "A"]}, {"roman": "Энди"},
        ):
            with self.subTest(override=override), self.assertRaises(pf45_smoke.SmokeFailure):
                proc = subprocess.CompletedProcess([], 0, self.output(**override))
                pf45_smoke.check_native_output(proc, index=index)

    def test_godot_script_error_invalidates_success_output(self) -> None:
        proc = subprocess.CompletedProcess([], 0, "SCRIPT ERROR: bad seek\n" + self.output())
        with self.assertRaisesRegex(pf45_smoke.SmokeFailure, "Godot reported"):
            pf45_smoke.check_native_output(proc)

    def test_nonzero_exit_invalidates_success_output(self) -> None:
        proc = subprocess.CompletedProcess([], 2, self.output())
        with self.assertRaisesRegex(pf45_smoke.SmokeFailure, "exited 2"):
            pf45_smoke.check_native_output(proc)


class LabProjectionTests(unittest.TestCase):
    def test_ref_replay_and_missing_local_evidence_stay_separate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            ref, local = run / "reference", run / "local"
            for path in (ref, local):
                path.mkdir()
            demo = pf45_smoke.ROOT / "PF4" / "demo"
            for name in ("summary.json", "scene-200000.json", "pairs.csv"):
                shutil.copyfile(demo / name, ref / name)
            (local / "plan.json").write_text('{"seeds":[47001],"limit":24}', encoding="utf-8")
            (local / "progress.json").write_text(
                '{"state":"PARTIAL","attempted":1,"valid":0,"reserved":1,"limit":24}',
                encoding="utf-8",
            )
            (local / "turns.jsonl").write_text(
                '{"seed":47001,"arm":"A","week":1,"event_id":0,"error":"ValueError"}\n',
                encoding="utf-8",
            )
            index = run / "index.json"
            index.write_text(
                json.dumps({
                    "schema": "pf4-index-v1", "status": "LOCAL_PARTIAL", "default_experiment": "LOCAL-v1",
                    "experiments": [
                        {"id": "REF-v1", "origin": "reference", "protocol_version": "REF-v1",
                         "artifacts": {"pairs_csv": "reference/pairs.csv"}},
                        {"id": "LOCAL-v1", "origin": "ollama", "protocol_version": "local-pilot-v1",
                         "artifacts": {"turns": "local/turns.jsonl"}},
                    ],
                }),
                encoding="utf-8",
            )
            data = build_lab_data(index)
            self.assertEqual(data["schema"], "pf4-lab-v1")
            self.assertEqual(data["roman"]["id"], "R-01")
            self.assertEqual(data["published"]["id"], "P-01")
            self.assertEqual(data["observed"]["id"], "P-01")
            synthetic, recorded = data["experiments"]
            self.assertEqual(synthetic["series"]["weeks"], list(range(1, 17)))
            week_two = [ep for ep in synthetic["episodes"]
                        if ep["seed"] == 200000 and ep["step"] == 2]
            self.assertEqual({ep["arm"] for ep in week_two}, {"A", "B", "C"})
            for ep in week_two:
                self.assertEqual((ep["frame_from"], ep["frame_to"]), (2, 3))
                if ep["arm"] == "C":  # The frozen REF scene only contains A/B poses.
                    self.assertIsNone(ep["scene_ref"])
                else:
                    self.assertEqual(ep["scene_ref"], "reference/scene-200000.json")
            self.assertEqual(recorded["counters"]["reserved"], 1)
            self.assertEqual(recorded["counters"]["valid"], 0)
            self.assertEqual(recorded["scenes"], [])
            self.assertEqual(len(recorded["episodes"]), 24)
            for ep in recorded["episodes"]:
                self.assertIsNone(ep["scene_ref"])
                self.assertIsNone(ep["match"])
                self.assertFalse(ep["valid"])
            rejected = next(ep for ep in recorded["episodes"] if ep["arm"] == "A" and ep["step"] == 1)
            self.assertEqual(rejected["missing_reason"], "ValueError")
            launched = make_launch_data(index)
            self.assertEqual(launched["default_experiment"], "REF-v1")
            legacy = next(exp for exp in launched["experiments"] if exp["id"] == "LOCAL-v1")
            self.assertTrue(legacy["diagnostics_only"])
            self.assertEqual((legacy["invalid_calls"], legacy["valid_calls"]), (1, 0))
            self.assertEqual(legacy["default_pair"][0], "A")
            frame = launched["records"]["LOCAL-v1"]["47001"]["branches"]["A"][1]
            self.assertEqual(frame["line"], "")
            self.assertIsNone(frame["action"])

    def test_run_never_reconstructs_missing_corrupt_or_stale_reference_scenes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            reference = run / "reference"
            reference.mkdir()
            demo = pf45_smoke.ROOT / "PF4" / "demo"
            for name in ("summary.json", "scene-200000.json"):
                shutil.copyfile(demo / name, reference / name)
            index = run / "index.json"
            index.write_text(json.dumps({
                "schema": "pf4-index-v1", "experiments": [
                    {"id": "REF-v1", "origin": "reference", "protocol_version": "REF-v1"}
                ],
            }), encoding="utf-8")
            original = json.loads((demo / "scene-200001.json").read_text(encoding="utf-8"))
            stale = json.loads(json.dumps(original))
            stale["branches"]["A"][1]["line"] = "Чужая реплика."
            scene = reference / "scene-200001.json"
            for text in (None, "{ broken", json.dumps(stale)):
                with self.subTest(text=None if text is None else text[:32]):
                    if text is not None:
                        scene.write_text(text, encoding="utf-8")
                    payload = make_launch_data(index)
                    self.assertIn(200001, payload["reference_unavailable"])
                    self.assertNotIn("200001", payload["records"]["REF-v1"])
                    self.assertIn("200000", payload["records"]["REF-v1"])
            scene.write_text(json.dumps(original), encoding="utf-8")
            self.assertIn("200001", make_launch_data(index)["records"]["REF-v1"])


class LabLauncherTests(unittest.TestCase):
    def test_default_case_checks_new_recording_even_without_a_pf150_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "archive"
            archive.mkdir()
            index = archive / "index.json"
            write_packaged_index(index)
            missing = root / "runs" / "pf150-current" / "local-v11"
            with patch.object(app, "ROOT", root), \
                 patch("psyforge.pf4.paths.latest_verified_run", return_value=archive), \
                 patch("psyforge.godot.launch_case") as launch:
                app.main(["case", "--headless"])
                self.assertEqual(launch.call_args.kwargs["local_v11"], missing)
                app.main(["case", "--run", str(archive), "--headless"])
                self.assertIsNone(launch.call_args.kwargs["local_v11"])
            data = make_launch_data(index, local_v11=missing)
            self.assertEqual(data["default_experiment"], "REF-packaged")
            self.assertEqual(data["local_v11_warning"], "сохранённая запись не найдена")
            self.assertFalse(missing.parent.exists())

    def test_headless_launch_passes_validated_scene_to_the_native_lab(self) -> None:
        paths = []

        def fake_godot(cmd, *, cwd):
            self.assertEqual(cwd, pf45_smoke.ROOT)
            sep = cmd.index("--")
            self.assertEqual(cmd[:5], [
                "/fake/godot", "--path", str(pf45_smoke.ROOT / "PsyForgeWhite"),
                "--script", "res://pf4_lab/lab_main.gd",
            ])
            self.assertIn("--headless", cmd[:sep])
            self.assertIn("--verify=1", cmd[sep + 1:])
            paths.extend(Path(arg.removeprefix("--lab-data=")) for arg in cmd[sep + 1:]
                         if arg.startswith("--lab-data="))
            self.assertEqual(len(paths), 1)
            payload = pf45_smoke.read_object(paths[0])
            self.assertEqual(payload["schema"], "pf4-lab-v1")
            experiment = payload["default_experiment"]
            self.assertEqual(experiment, "REF-packaged")
            records = payload["records"][experiment]
            self.assertTrue(records)
            default_scene = next(iter(records.values()))
            self.assertIn("Роман", default_scene["roles"])
            self.assertEqual(set(default_scene["branches"]), {"A", "B", "C"})
            return subprocess.CompletedProcess(cmd, 17)

        with patch.object(godot, "find_godot", return_value="/fake/godot"), \
                patch.object(godot.subprocess, "run", side_effect=fake_godot):
            self.assertEqual(godot.launch_case(None, headless=True), 17)
        self.assertFalse(paths[0].exists())

    def test_invalid_explicit_scene_is_rejected_before_godot(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            index = Path(temp) / "index.json"
            write_packaged_index(index)
            scene = Path(temp) / "bad scene.json"
            scene.write_text('{"roles":[', encoding="utf-8")
            with patch.object(godot, "find_godot") as find:
                with self.assertRaises(SystemExit):
                    godot.launch_case(index, scene_path=scene, headless=True)
                find.assert_not_called()


if __name__ == "__main__":
    unittest.main()
