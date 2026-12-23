"""Offline tests for tools/pf6_accept.py (no Ollama, temp dirs for negatives)."""
from __future__ import annotations

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Pf6AcceptOffline(unittest.TestCase):
    def test_negative_suite_detects_tampering(self) -> None:
        from tools import pf6_accept

        outcomes = pf6_accept.run_negative_tamper_suite()
        self.assertGreaterEqual(len(outcomes), 4)
        for name, ok, detail in outcomes:
            with self.subTest(case=name):
                self.assertTrue(ok, detail)

    def test_metrics_match_helper(self) -> None:
        from tools import pf6_accept

        a = {
            "origin": "local",
            "planned": 4,
            "spatial": [],
            "comparisons": [{"pair": "S−D", "n": 0, "pp": None, "seeds": []}],
        }
        b = deepcopy(a)
        ok, _ = pf6_accept._metrics_match(a, b)
        self.assertTrue(ok)
        b["comparisons"][0]["n"] = 1
        ok, why = pf6_accept._metrics_match(a, b)
        self.assertFalse(ok)
        self.assertIn("S", why)

    def test_accept_on_fixture_run_dir(self) -> None:
        from tools import pf6_accept

        with tempfile.TemporaryDirectory() as td:
            run_dir = Path(td) / "out"
            study = run_dir / "study"
            study.mkdir(parents=True)
            real_study = ROOT / "runs" / "pf6-first" / "study"
            if not real_study.is_dir():
                self.skipTest("runs/pf6-first/study missing")
            for name in ("plan.json", "watermark.json"):
                src = real_study / name
                if src.is_file():
                    (study / name).write_bytes(src.read_bytes())
            attempts = study / "attempts"
            attempts.mkdir()
            for src in real_study.glob("*-*.json"):
                (study / src.name).write_bytes(src.read_bytes())

            reader = run_dir / "reader"
            reader.mkdir()
            (reader / "index.html").write_text(
                "<!doctype html><html><body>fixture reader</body></html>",
                encoding="utf-8",
            )
            (reader / "metrics.json").write_text(
                json.dumps(
                    {
                        "origin": "local",
                        "planned": 4,
                        "spatial": [],
                        "comparisons": [
                            {"n": 0, "pair": "S−D", "pp": None, "seeds": []},
                            {"n": 0, "pair": "K−D", "pp": None, "seeds": []},
                            {"n": 0, "pair": "S−K", "pp": None, "seeds": []},
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            payload = pf6_accept.run_acceptance(run_dir)
            axes = {a["axis"]: a["status"] for a in payload["axes"]}
            self.assertIn(axes["program"], ("PASS", "PARTIAL"))
            self.assertIn(axes["archive_LOCAL"], ("PASS", "PARTIAL", "FAIL"))
            self.assertFalse(payload["summary"]["critical_fail"] or axes["program"] == "FAIL")

    def test_real_out_smoke(self) -> None:
        from tools import pf6_accept

        run_dir = ROOT / "runs" / "pf6-first"
        if not run_dir.is_dir():
            self.skipTest("no runs/pf6-first")
        payload = pf6_accept.run_acceptance(run_dir)
        self.assertIn("axes", payload)
        for ax in payload["axes"]:
            self.assertIn(ax["status"], ("PASS", "PARTIAL", "FAIL", "SKIP"))


if __name__ == "__main__":
    unittest.main()