"""Synthetic PF6 findings recompute from actions."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from psyforge.pf6.findings import (  # noqa: E402
    contrast_t4,
    load_branches,
    recompute_wave,
    update_findings,
    wave_point,
)
from psyforge.pf6.memory_view import memory_for_next_meeting  # noqa: E402


def _outside(wave: int, probe: int, action: str, *, eid: int, line: str = "тест") -> dict:
    return dict(
        id=eid,
        wave=wave,
        actor="outside",
        line=line,
        action=action,
        attempt=1,
        probe=probe,
        source="local",
        start_ms=0,
        end_ms=1000,
    )


def _branch(seed: int, arm: str, events: list[dict], measures: dict | None = None, state: str = "running") -> dict:
    m = measures or {}
    for ev in events:
        if ev.get("actor") == "outside" and ev.get("probe") is not None:
            m[f'{ev["wave"]}.{ev["probe"]}'] = ev["action"]
    return dict(seed=seed, arm=arm, origin="fixture", events=events, measures=m, state=state, summary={})


class FindingsTests(unittest.TestCase):
    def test_i1_i2_and_c_from_actions(self) -> None:
        b = _branch(
            61001,
            "D",
            [
                _outside(0, 0, "ask", eid=1),
                _outside(0, 1, "press", eid=2),
                _outside(4, 0, "wait", eid=3),
                _outside(4, 1, "accept", eid=4),
            ],
        )
        t0 = recompute_wave(b, 0)
        self.assertEqual(t0["known"], 2)
        self.assertEqual(t0["i1"]["value"], 1)
        self.assertEqual(t0["i2"]["value"], 0)
        self.assertEqual(t0["c"], 1)

        t4 = recompute_wave(b, 4)
        self.assertEqual(t4["i1"]["value"], 0)
        self.assertEqual(t4["i2"]["value"], 1)
        self.assertTrue(t4["wait"])
        self.assertEqual(t4["c"], 1)

        row = wave_point(b, 4, baseline=t0)
        self.assertEqual(row["delta_from_t0"], 0)

    def test_incomplete_null_sum(self) -> None:
        b = _branch(61001, "S", [_outside(1, 0, "ask", eid=1)])
        w = recompute_wave(b, 1)
        self.assertEqual(w["known"], 1)
        self.assertIsNone(w["c"])
        row = wave_point(b, 1, baseline=None)
        self.assertIsNone(row["compare_sum"])
        self.assertIsNone(row["delta_from_t0"])

    def test_pause_not_failure(self) -> None:
        b = _branch(
            61001,
            "D",
            [_outside(2, 0, "pause", eid=1), _outside(2, 1, "accept", eid=2)],
        )
        w = recompute_wave(b, 2)
        self.assertEqual(w["known"], 1)
        self.assertIsNone(w["i1"]["value"])
        self.assertEqual(w["i1"]["status"], "pause")

    def test_t4_pairs_pp_and_tie(self) -> None:
        mk = lambda arm, c0, c1: _branch(  # noqa: E731
            61001,
            arm,
            [
                _outside(0, 0, "ask", eid=1),
                _outside(0, 1, "press", eid=2),
                _outside(4, 0, "ask" if c0 else "press", eid=3),
                _outside(4, 1, "accept" if c1 else "wait", eid=4),
            ],
        )
        s = mk("S", True, True)  # C=2
        d = mk("D", True, False)  # C=1
        k = mk("K", False, False)  # C=0
        rows = contrast_t4([s, d, k])
        sd = next(r for r in rows if r["pair"] == "S−D")
        self.assertEqual(sd["numerator"], 1)
        self.assertEqual(sd["mean_pp"], 50.0)
        self.assertEqual(sd["seeds"][0]["pp"], 50.0)
        tie = _branch(
            61002,
            "S",
            [
                _outside(0, 0, "ask", eid=1),
                _outside(0, 1, "accept", eid=2),
                _outside(4, 0, "ask", eid=3),
                _outside(4, 1, "accept", eid=4),
            ],
        )
        tie_d = _branch(
            61002,
            "D",
            [
                _outside(0, 0, "ask", eid=1),
                _outside(0, 1, "accept", eid=2),
                _outside(4, 0, "ask", eid=3),
                _outside(4, 1, "accept", eid=4),
            ],
        )
        rows2 = contrast_t4([tie, tie_d])
        sd2 = next(r for r in rows2 if r["pair"] == "S−D")
        row61002 = next(r for r in sd2["seeds"] if r["seed"] == 61002)
        self.assertEqual(row61002["pp"], 0)
        self.assertTrue(row61002["tie"])

    def test_memory_next_meeting(self) -> None:
        b = dict(
            seed=61001,
            arm="D",
            events=[
                dict(id=10, wave=1, actor="client", action="speak", line="a", context_refs=[1, 2]),
                dict(id=1, wave=0, actor="outside", action="ask", line="x"),
                dict(id=2, wave=0, actor="outside", action="accept", line="y"),
            ],
        )
        mem = memory_for_next_meeting(b, after_wave=0)
        self.assertTrue(mem["found"])
        self.assertEqual(mem["meeting_wave"], 1)
        self.assertEqual(mem["context_refs"], [1, 2])

    def test_update_findings_writes_out(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            study = out / "study"
            study.mkdir()
            b = _branch(
                61001,
                "D",
                [_outside(0, 0, "ask", eid=1), _outside(0, 1, "accept", eid=2)],
            )
            (study / "61001-D.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            findings = update_findings(out)
            self.assertTrue((out / "findings.json").is_file())
            self.assertTrue((out / "NOW.md").is_file())
            self.assertEqual(findings["schema"], "pf6-findings-v1")
            loaded = load_branches(study)
            self.assertEqual(len(loaded), 1)


if __name__ == "__main__":
    unittest.main()