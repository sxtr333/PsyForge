"""PF6 arm alignment: wave/situation/turn, not wall_ms."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from psyforge.pf6.compare import build_compare


def _ev(wave: int, eid: int, actor: str, action: str, line: str, *, probe: int | None = None, attempt: int | None = 1):
    row = {
        "id": eid,
        "wave": wave,
        "actor": actor,
        "action": action,
        "line": line,
        "attempt": attempt,
        "source": "local",
        "start_ms": eid * 1000,
        "end_ms": eid * 1000 + 500,
    }
    if probe is not None:
        row["probe"] = probe
    return row


def _branch(arm: str, events: list[dict]) -> dict:
    return {
        "seed": 61001,
        "arm": arm,
        "origin": "fixture",
        "state": "running",
        "events": events,
        "measures": {},
        "summary": {"waves": [], "changes": [], "spatial": False},
    }


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.td = TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.study = Path(self.td.name)

    def _save(self, arm: str, events: list[dict]) -> None:
        path = self.study / f"61001-{arm}.json"
        path.write_text(json.dumps(_branch(arm, events), ensure_ascii=False), encoding="utf-8")

    def test_same_words_and_actions_explicit_no_difference(self):
        shared = [
            _ev(0, 1, "world", "situation", "Сцена A", probe=0, attempt=None),
            _ev(0, 2, "outside", "ask", "Один текст", probe=0),
            _ev(0, 3, "system", "effect", "следствие", probe=0, attempt=None),
        ]
        self._save("S", shared)
        self._save("D", [dict(e) for e in shared])
        out = build_compare(61001, "S", "D", self.study)
        self.assertTrue(out["no_difference"])
        self.assertIsNone(out["first_divergence"])
        self.assertEqual(out["schema"], "pf6.compare/1")
        dest = Path(out["path"])
        self.assertTrue(dest.is_file())
        self.assertEqual(dest.name, "61001-S-D.compare.json")
        self.assertEqual(dest.parent.name, "compare")
        self.assertFalse((self.study / "61001-S-D.compare.json").exists())

    def test_words_diverged_not_action_difference(self):
        self._save(
            "S",
            [
                _ev(0, 1, "world", "situation", "Сцена", probe=0, attempt=None),
                _ev(0, 2, "outside", "ask", "Текст слева", probe=0),
            ],
        )
        self._save(
            "D",
            [
                _ev(0, 1, "world", "situation", "Сцена", probe=0, attempt=None),
                _ev(0, 2, "outside", "ask", "Текст справа", probe=0),
            ],
        )
        out = build_compare(61001, "S", "D", self.study)
        self.assertFalse(out["no_difference"])
        self.assertEqual(out["first_divergence"]["kind"], "words_diverged")
        markers = [m["marker"] for m in out["timeline"]]
        self.assertIn("words_diverged", markers)
        self.assertNotIn("actions_diverged_outside", markers)

    def test_outside_action_divergence_and_reconverge(self):
        self._save(
            "S",
            [
                _ev(0, 1, "world", "situation", "Сцена", probe=0, attempt=None),
                _ev(0, 2, "outside", "ask", "A", probe=0),
                _ev(1, 3, "world", "situation", "Сцена2", probe=0, attempt=None),
                _ev(1, 4, "outside", "accept", "B", probe=0),
            ],
        )
        self._save(
            "D",
            [
                _ev(0, 1, "world", "situation", "Сцена", probe=0, attempt=None),
                _ev(0, 2, "outside", "wait", "A2", probe=0),
                _ev(1, 3, "world", "situation", "Сцена2", probe=0, attempt=None),
                _ev(1, 4, "outside", "accept", "B2", probe=0),
            ],
        )
        out = build_compare(61001, "S", "D", self.study)
        self.assertEqual(out["first_divergence"]["kind"], "actions_diverged_outside")
        self.assertIsNotNone(out["return_to_same_action"])
        self.assertEqual(out["return_to_same_action"]["action"], "accept")
        self.assertTrue(out["return_to_same_action"]["words_still_differ"])

    def test_meeting_turn_sync_by_slot(self):
        self._save(
            "S",
            [
                _ev(1, 1, "world", "open", "встреча", attempt=None),
                _ev(1, 2, "guide", "speak", "Привет", attempt=1),
                _ev(1, 3, "client", "speak", "Ответ", attempt=2),
                _ev(1, 4, "system", "close", "конец", attempt=None),
            ],
        )
        self._save(
            "D",
            [
                _ev(1, 1, "world", "open", "встреча", attempt=None),
                _ev(1, 2, "guide", "speak", "Привет", attempt=1),
                _ev(1, 3, "client", "speak", "Другой ответ", attempt=2),
                _ev(1, 4, "system", "close", "конец", attempt=None),
            ],
        )
        out = build_compare(61001, "S", "D", self.study)
        client_row = next(r for r in out["timeline"] if r["sync_key"] == ["wave", 1, "meeting", 1])
        self.assertEqual(client_row["marker"], "words_diverged")

    def test_incomplete_pair_null_without_fabrication(self):
        self._save("S", [_ev(0, 1, "world", "situation", "Сцена", probe=0, attempt=None), _ev(0, 2, "outside", "ask", "A", probe=0)])
        self._save("D", [_ev(0, 1, "world", "situation", "Сцена", probe=0, attempt=None)])
        out = build_compare(61001, "S", "D", self.study)
        self.assertFalse(out["no_difference"])
        self.assertEqual(len(out["incomplete_pairs"]), 1)
        inc = out["incomplete_pairs"][0]
        self.assertTrue(inc["left"])
        self.assertFalse(inc["right"])
        outside = next(r for r in out["timeline"] if r["marker"] == "incomplete")
        self.assertIsNone(outside["right"])

    def test_study_nested_under_out(self):
        root = Path(self.td.name) / "runs-pf6"
        nested = root / "study"
        nested.mkdir(parents=True)
        self.study = nested
        self.test_same_words_and_actions_explicit_no_difference()


if __name__ == "__main__":
    unittest.main()