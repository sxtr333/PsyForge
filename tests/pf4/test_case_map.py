"""Проверки psyforge.pf4.case_map — без Ollama."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from psyforge.pf4 import case_map as cm


class CaseMapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = cm.load_bundle()

    def test_default_bundle_integrity(self) -> None:
        self.assertEqual(self.bundle.avatar["id"], cm.ROMAN_ID)
        self.assertEqual(self.bundle.entry["id"], cm.P01_ID)
        self.assertEqual(self.bundle.observed["id"], cm.P01_ID)
        self.assertEqual(len(self.bundle.entry["edges"]), cm.P01_ENTRY_EDGES)
        self.assertEqual(len(self.bundle.avatar["edges"]), cm.ROMAN_EDGES)

    def test_roman_projection_whitelist(self) -> None:
        proj = cm.roman_prompt_projection(self.bundle.avatar)
        self.assertEqual(set(proj), set(cm.ROMAN_PROMPT_KEYS))
        self.assertIn("Мне 29 лет", proj["profile"])
        for forbidden in ("nodes", "edges", "origin", "scope", "id", "name"):
            self.assertNotIn(forbidden, proj)

    def test_p01_panel_separate_from_roman(self) -> None:
        panel = cm.p01_reference_panel(self.bundle.entry, self.bundle.observed)
        self.assertEqual(panel["id"], cm.P01_ID)
        self.assertEqual(len(panel["edges"]), cm.P01_ENTRY_EDGES)
        self.assertTrue(all("attribution" in row for row in panel["edges"]))
        self.assertGreaterEqual(len(panel["unknowns"]), 1)
        roman_blob = cm.dumps_stable(cm.roman_prompt_projection(self.bundle.avatar))
        cm.assert_roman_prompt_clean(roman_blob)
        self.assertEqual(panel["alias"], "Энди")
        self.assertIn("BEST-Index", panel["series"][0][0])

    def test_observed_times_only_three_points(self) -> None:
        times = self.bundle.observed["times"]
        self.assertEqual(len(times), cm.OBSERVED_TIME_POINTS)
        for _name, values, direction in self.bundle.observed["series"]:
            self.assertEqual(len(values), len(times))
            self.assertIn(direction, ("↑", "↓"))

    def test_p01_isolation_in_prompt_payload(self) -> None:
        profile = cm.roman_prompt_projection(self.bundle.avatar)
        payload = {
            "profile": profile,
            "partner": "Мама",
            "event": "Можно я сначала всё расскажу?",
            "options": {"listen": "дать договорить"},
            "exercise": "",
            "journal": [],
        }
        text = cm.dumps_stable(payload)
        leaks = cm.scan_roman_prompt_leaks(text)
        self.assertEqual(leaks, [], msg=f"утечки: {leaks}")
        polluted = dict(payload, profile=profile["profile"] + " BEST-Index")
        with self.assertRaises(cm.CaseMapError):
            cm.assert_roman_prompt_clean(cm.dumps_stable(polluted))

    def test_substituting_observed_does_not_change_roman(self) -> None:
        before = cm.roman_prompt_projection(self.bundle.avatar)
        tweaked = copy.deepcopy(self.bundle.observed)
        tweaked["series"][0][1][0] = 999
        cm.validate_observed_times(tweaked)
        after = cm.roman_prompt_projection(self.bundle.avatar)
        self.assertEqual(before, after)

    def test_branch_journal_no_future_or_other_arm(self) -> None:
        journal = [
            dict(arm="A", step=1, event="e1", line="l1", note="n1"),
            dict(arm="B", step=1, event="secret", line="чужая", note=""),
            dict(arm="A", step=2, event="e2", line="l2", note="n2"),
        ]
        mem = cm.branch_journal("A", journal, step=3, limit=4)
        self.assertEqual(len(mem), 2)
        self.assertTrue(all("secret" not in json.dumps(x, ensure_ascii=False) for x in mem))
        with self.assertRaises(cm.CaseMapError):
            cm.branch_journal("A", journal, step=2)
        with self.assertRaises(cm.CaseMapError):
            cm.assert_branch_isolated("A", [dict(arm="B", step=1, event="e", line="l", note="")])

    def test_cross_branch_line_leak(self) -> None:
        viewer = cm.branch_journal(
            "C",
            [dict(arm="C", step=1, event="x", line="моя", note="")],
            step=2,
        )
        payload = dict(profile=cm.roman_prompt_projection(self.bundle.avatar), journal=viewer)
        cm.assert_no_cross_branch_facts("C", payload, other_lines=["чужая реплика из B"])
        with self.assertRaises(cm.CaseMapError):
            cm.assert_no_cross_branch_facts(
                "C",
                dict(journal=[dict(arm="B", step=1, event="e", line="l", note="")]),
            )

    def test_invalid_roman_card(self) -> None:
        bad = copy.deepcopy(self.bundle.avatar)
        bad["edges"].pop()
        with self.assertRaises(cm.CaseMapError):
            cm.validate_roman_card(bad)

    def test_load_from_temp_paths(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pf4 = root / "PF4"
            (pf4 / "case").mkdir(parents=True)
            (pf4 / "research").mkdir(parents=True)
            (pf4 / "case" / "avatar.json").write_text(
                json.dumps(self.bundle.avatar, ensure_ascii=False), encoding="utf-8"
            )
            (pf4 / "case" / "entry.json").write_text(
                json.dumps(self.bundle.entry, ensure_ascii=False), encoding="utf-8"
            )
            (pf4 / "research" / "observed.json").write_text(
                json.dumps(self.bundle.observed, ensure_ascii=False), encoding="utf-8"
            )
            paths = cm.CasePaths(
                pf4_root=pf4,
                avatar=pf4 / "case" / "avatar.json",
                entry=pf4 / "case" / "entry.json",
                observed=pf4 / "research" / "observed.json",
            )
            loaded = cm.load_bundle(paths)
            self.assertEqual(loaded.avatar["name"], "Роман")


if __name__ == "__main__":
    unittest.main()