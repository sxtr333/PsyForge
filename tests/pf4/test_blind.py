"""PF4 blind queue and review metrics (offline)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from psyforge.pf4 import blind as bl


def _sample_turns() -> list[dict]:
    return [
        {
            "seed": 47001,
            "arm": "A",
            "week": 5,
            "event_id": 0,
            "call": 1,
            "response": {"line": "Я тебя слушаю.", "action": "listen", "note": ""},
        },
        {
            "seed": 47001,
            "arm": "B",
            "week": 5,
            "event_id": 0,
            "call": 2,
            "response": {"line": "Продолжай, пожалуйста.", "action": "listen", "note": ""},
        },
        {
            "seed": 47001,
            "arm": "A",
            "week": 6,
            "event_id": 3,
            "call": 3,
            "response": {"line": "Давай зафиксируем время.", "action": "agree", "note": ""},
        },
    ]


class BlindTests(unittest.TestCase):
    def test_cards_hide_arm_and_stable_shuffle(self) -> None:
        rows = _sample_turns()
        items_a, _map_a = bl.build_blind_items(rows, seed=99)
        items_b, _map_b = bl.build_blind_items(rows, seed=99)
        self.assertEqual([x["item_id"] for x in items_a], [x["item_id"] for x in items_b])
        for card in items_a:
            self.assertIn("item_id", card)
            self.assertIn("situation", card)
            self.assertIn("line", card)
            blob = json.dumps(card, ensure_ascii=False)
            for forbidden in ("arm", "seed", "47001", "week", "action", "match", "score"):
                self.assertNotIn(forbidden, blob.lower())
        partners = {c["situation"].split(":", 1)[0] for c in items_a}
        self.assertIn("Мама", partners)

    def test_write_blind_html_and_mapping(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "local").mkdir()
            with (run / "local" / "turns.jsonl").open("w", encoding="utf-8") as f:
                for row in _sample_turns():
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            out = bl.write_blind_html(run, seed=99123)
            self.assertTrue(out.is_file())
            html = out.read_text(encoding="utf-8")
            self.assertIn("UNREVIEWED", html)
            self.assertNotIn('"arm"', html)
            for article in html.split("<article")[1:]:
                self.assertNotIn("47001", article)
            mapping = json.loads((run / "blind_mapping.json").read_text(encoding="utf-8"))
            self.assertEqual(mapping["schema"], bl.SCHEMA_MAPPING)
            self.assertEqual(mapping["shuffle_seed"], 99123)
            self.assertEqual(len(mapping["items"]), len(mapping["mapping"]))
            arms = {m["arm"] for m in mapping["mapping"]}
            self.assertEqual(arms, {"A", "B"})

    def test_long_cyrillic_line_on_card(self) -> None:
        long_line = "Ё" + "а" * 400 + "?"
        rows = [
            {
                "seed": 47001,
                "arm": "C",
                "week": 1,
                "event_id": 6,
                "call": 9,
                "response": {"line": long_line, "action": "listen", "note": "x"},
            }
        ]
        items, _ = bl.build_blind_items(rows, seed=1)
        self.assertEqual(items[0]["line"], long_line)
        html = bl._template(items, shuffle_seed=1)
        self.assertIn(long_line[:40], html)

    def test_import_and_kappa(self) -> None:
        items, _ = bl.build_blind_items(_sample_turns(), seed=7)
        ids = [x["item_id"] for x in items]
        r1 = {
            "schema": bl.SCHEMA_RESPONSES,
            "rater_id": "alice",
            "labels": [
                {"item_id": ids[0], "category": "listen"},
                {"item_id": ids[1], "category": "ask"},
            ],
        }
        r2 = {
            "schema": bl.SCHEMA_RESPONSES,
            "rater_id": "bob",
            "labels": [
                {"item_id": ids[0], "category": "listen"},
                {"item_id": ids[1], "category": "listen"},
            ],
        }
        bl.validate_responses_export(r1)
        pairs = bl.pair_labels(r1, r2)
        self.assertEqual(len(pairs), 2)
        self.assertAlmostEqual(bl.observed_agreement(pairs), 0.5)
        kappa = bl.cohen_kappa(pairs)
        self.assertIsNotNone(kappa)

    def test_kappa_zero_denominator(self) -> None:
        pairs = [("a", "listen", "listen"), ("b", "listen", "listen")]
        self.assertIsNone(bl.cohen_kappa(pairs, categories=["listen"]))

    def test_summarize_unreviewed(self) -> None:
        summary = bl.summarize_blind_reviews([])
        self.assertEqual(summary["status"], "UNREVIEWED")
        self.assertEqual(summary["cohen_kappa"], None)

    def test_reject_bad_export(self) -> None:
        with self.assertRaises(ValueError):
            bl.validate_responses_export({"schema": "other", "rater_id": "x", "labels": []})
        with self.assertRaises(ValueError):
            bl.validate_responses_export(
                {
                    "schema": bl.SCHEMA_RESPONSES,
                    "rater_id": "x",
                    "labels": [{"item_id": "1", "category": "bad"}],
                }
            )


if __name__ == "__main__":
    unittest.main()