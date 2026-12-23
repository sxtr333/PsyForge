"""Сквозные негативные проверки PF4 (BRIEF § обязательные негативные тесты)."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "PF4"))

from psyforge.pf4 import case_map as cm
from psyforge.pf4.analysis import analyze_local_turns, detect_duplicate_keys, load_turns_jsonl
from psyforge.pf4.blind import write_blind_html
from psyforge.pf4.local_pilot import pilot_lock_path, run_local_pilot
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import pf4_check  # noqa: E402


class P01TamperTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = cm.load_bundle()

    def test_observed_substitution_leaves_roman_prompt(self) -> None:
        before, after = pf4_check.p01_tamper_prompt_unchanged(self.bundle)
        self.assertEqual(before, after)

    def test_p01_panel_not_merged_into_roman(self) -> None:
        panel = cm.p01_reference_panel(self.bundle.entry, self.bundle.observed)
        roman = cm.roman_prompt_projection(self.bundle.avatar)
        panel_blob = cm.dumps_stable(panel)
        roman_blob = cm.dumps_stable(roman)
        self.assertNotIn(panel_blob, roman_blob)
        cm.assert_roman_prompt_clean(roman_blob)

    def test_entry_edge_tamper_does_not_change_roman(self) -> None:
        before = cm.roman_prompt_projection(self.bundle.avatar)
        entry = copy.deepcopy(self.bundle.entry)
        entry["edges"][0][2] = "подменённое описание связи"
        after = cm.roman_prompt_projection(self.bundle.avatar)
        self.assertEqual(before, after)
        self.assertEqual(len(pf4_check.collect_run_path_violations(ROOT, {"experiments": []})), 0)


class BranchIsolationTests(unittest.TestCase):
    def test_actions_from_b_not_visible_in_a_journal(self) -> None:
        secret = "реплика-ветки-B-только"
        journal = [
            dict(arm="A", step=1, event="e1", line="своя", note=""),
            dict(arm="B", step=1, event="e2", line=secret, note=""),
            dict(arm="A", step=2, event="e3", line="своя2", note=""),
        ]
        mem = cm.branch_journal("A", journal, step=3)
        blob = json.dumps(mem, ensure_ascii=False)
        self.assertNotIn(secret, blob)
        with self.assertRaises(cm.CaseMapError):
            cm.assert_no_cross_branch_facts("A", dict(journal=journal))

    def test_c_arm_never_sees_ab_notes(self) -> None:
        journal = [
            dict(arm="A", step=1, event="a", line="la", note="na"),
            dict(arm="B", step=1, event="b", line="lb", note="nb"),
            dict(arm="C", step=1, event="c", line="lc", note="nc"),
        ]
        mem = cm.branch_journal("C", journal, step=2)
        self.assertEqual(len(mem), 1)
        self.assertEqual(mem[0]["line"], "lc")


class RefNegativeTests(unittest.TestCase):
    def test_target_swap_changes_score_not_policy(self) -> None:
        self.assertTrue(pf4_check.ref_target_swap_changes_ok_not_action(34))

    def test_placebo_identical_to_control_actions(self) -> None:
        for seed in range(6):
            self.assertTrue(pf4_check.ref_control_placebo_matches(seed))

    def test_no_memory_tail_matches_control(self) -> None:
        for seed in range(6):
            self.assertTrue(pf4_check.ref_no_memory_matches_control_tail(seed))


class TurnsIntegrityTests(unittest.TestCase):
    def test_incomplete_jsonl_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "turns.jsonl"
            path.write_text('{"seed":47001,"arm":"A"\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_turns_jsonl(path)

    def test_duplicate_keys_flagged(self) -> None:
        row = dict(seed=47001, arm="A", week=1, event_id=0, call=1, response=dict(action="listen", line="x", note=""))
        dupes = detect_duplicate_keys([row, row])
        self.assertEqual(len(dupes), 1)
        sym = analyze_local_turns([row, row]).to_dict()["symmetry"]
        self.assertIn("duplicate_turn_keys", sym["issues"])

    def test_long_cyrillic_turns_analyze(self) -> None:
        line = "Ё" * 4000 + " — уточняю детали разговора."
        row = dict(
            seed=47001,
            arm="A",
            week=1,
            event_id=0,
            call=1,
            response=dict(action="listen", line=line, note="н" * 500),
        )
        out = analyze_local_turns([row]).to_dict()
        self.assertEqual(out["n_valid"], 0)

    def test_html_in_response_detected_in_blind_export(self) -> None:
        malicious = '<script>alert("x")</script>'
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder) / "run"
            local = run / "local"
            local.mkdir(parents=True)
            turn = dict(
                seed=47001,
                arm="A",
                week=1,
                call=1,
                event_id=0,
                response=dict(action="listen", line=malicious, note=""),
            )
            (local / "turns.jsonl").write_text(json.dumps(turn, ensure_ascii=False) + "\n", encoding="utf-8")
            html_path = write_blind_html(run)
            html = html_path.read_text(encoding="utf-8")
            self.assertNotIn(malicious, html)
            self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", html)


class RunBoundaryTests(unittest.TestCase):
    def test_index_path_escape_detected(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder).resolve()
            doc = {
                "schema": "pf4-index-v1",
                "experiments": [{"artifacts": {"turns": "../../../etc/passwd"}}],
                "ui": {},
            }
            issues = pf4_check.collect_run_path_violations(run, doc)
            self.assertTrue(any(".." in i or "escapes" in i for i in issues))

    def test_unsupported_index_schema(self) -> None:
        self.assertIsNotNone(pf4_check.validate_index_schema({"schema": "pf4-index-v0"}))

    def test_fixtures_only_in_temp_not_production(self) -> None:
        """Tampered copies live in temp; production PF4 paths stay untouched."""
        prod = ROOT / "PF4" / "case" / "avatar.json"
        before_sha = prod.read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            tmp_avatar = Path(folder) / "avatar.json"
            tmp_avatar.write_text(prod.read_text(encoding="utf-8"), encoding="utf-8")
            tweaked = json.loads(tmp_avatar.read_text(encoding="utf-8"))
            tweaked["profile"] = tweaked["profile"] + " BEST-Index leak"
            tmp_avatar.write_text(json.dumps(tweaked, ensure_ascii=False), encoding="utf-8")
            loaded = json.loads(tmp_avatar.read_text(encoding="utf-8"))
            with self.assertRaises(cm.CaseMapError):
                cm.assert_roman_prompt_clean(cm.dumps_stable(cm.roman_prompt_projection(loaded)))
        self.assertEqual(prod.read_bytes(), before_sha)


class PilotAndReplayTests(unittest.TestCase):
    def test_pilot_exclusive_lock_without_ollama(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder) / "pf4-test"
            lock = pilot_lock_path(run)
            lock.parent.mkdir(parents=True)
            lock.write_text("started\n", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                run_local_pilot(run)

    def test_pf4_check_main_offline(self) -> None:
        with patch.object(sys, "argv", ["pf4_check.py", "--offline"]):
            with patch.object(pf4_check, "run_offline_checks", return_value=[]):
                self.assertEqual(pf4_check.main(), 0)


if __name__ == "__main__":
    unittest.main()