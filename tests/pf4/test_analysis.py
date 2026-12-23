"""Independent LOCAL-v1 analysis from turns.jsonl."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "PF4"))

from psyforge.pf4.analysis import (  # noqa: E402
    SCHEMA_LOCAL_ANALYSIS,
    analyze_local_turns,
    deck,
    detect_duplicate_keys,
    load_turns_jsonl,
    recompute_match,
    sensitivity_bounds_pp,
    target_for_event,
    write_local_analysis,
)


def _turn(
    *,
    seed: int,
    arm: str,
    week: int,
    call: int,
    event_id: int,
    action: str,
    line: str = "ok",
    note: str = "",
) -> dict:
    return dict(
        seed=seed,
        arm=arm,
        week=week,
        event_id=event_id,
        call=call,
        response=dict(action=action, line=line, note=note),
        match=int(action == target_for_event(event_id)),
    )


def _full_triplet_rows(seed: int, actions: dict[str, list[str]], start_call: int) -> list[dict]:
    order = deck(seed)
    rows: list[dict] = []
    call = start_call
    for arm in ("C", "A", "B"):
        for week in range(1, 9):
            eid = order[week - 1]
            action = actions[arm][week - 1]
            note = "x" if week < 5 else ""
            rows.append(
                _turn(
                    seed=seed,
                    arm=arm,
                    week=week,
                    call=call,
                    event_id=eid,
                    action=action,
                    note=note,
                )
            )
            call += 1
    return rows


class AnalysisTests(unittest.TestCase):
    def test_sensitivity_bounds_formula(self) -> None:
        # N=2 valid, diffs +0.5 and +0.25 in unit scale -> per_seed_pp [50, 25]
        lo, hi = sensitivity_bounds_pp([50.0, 25.0], n_valid=2)
        self.assertAlmostEqual(lo, 100.0 * (0.5 + 0.25 - 2) / 4)
        self.assertAlmostEqual(hi, 100.0 * (0.5 + 0.25 + 2) / 4)

    def test_recompute_independent_of_stored_match(self) -> None:
        eid = deck(47001)[4]
        row = _turn(
            seed=47001,
            arm="A",
            week=5,
            call=1,
            event_id=eid,
            action=target_for_event(eid),
        )
        row["match"] = 0
        self.assertEqual(recompute_match(row), 1)

    def test_d_ba_from_synthetic(self) -> None:
        seed = 47001
        order = deck(seed)
        # Weeks 5–8 only matter for S_ij; train with perfect matches.
        def acts(hits: int) -> list[str]:
            base = [target_for_event(order[i]) for i in range(8)]
            for w in range(4, 8):
                base[w] = "defer" if w - 4 >= hits else target_for_event(order[w])
            return base

        rows = _full_triplet_rows(
            seed,
            dict(A=acts(4), B=acts(2), C=acts(4)),
            1,
        )
        out = analyze_local_turns(rows).to_dict()
        cmp_ = out["comparisons"]["B_minus_A"]
        self.assertEqual(cmp_["n_valid"], 1)
        # B: 2/4, A: 4/4 -> diff = -0.5 -> -50 pp
        self.assertAlmostEqual(cmp_["delta_pp"], -50.0)
        self.assertEqual(out["n_valid"], 1)
        self.assertAlmostEqual(out["coverage"], 0.25)

    def test_null_when_no_valid_triplets(self) -> None:
        out = analyze_local_turns([]).to_dict()
        self.assertEqual(out["n_valid"], 0)
        self.assertIsNone(out["comparisons"]["B_minus_A"]["delta_pp"])
        self.assertEqual(out["status"], "EMPTY")

    def test_duplicate_detection(self) -> None:
        row = _turn(seed=47001, arm="A", week=1, call=1, event_id=0, action="listen", note="n")
        dupes = detect_duplicate_keys([row, row])
        self.assertEqual(len(dupes), 1)

    def test_symmetry_event_deck(self) -> None:
        seed = 47002
        eid = deck(seed)[0]
        bad = _turn(
            seed=seed,
            arm="A",
            week=1,
            call=1,
            event_id=7 if eid != 7 else 0,
            action=target_for_event(eid),
            note="n",
        )
        sym = analyze_local_turns([bad]).to_dict()["symmetry"]
        self.assertIn("event_id_deck", sym["issues"])

    def test_pilot_fixture_independent(self) -> None:
        try:
            import pilot as p  # type: ignore[import-not-found]
        except ImportError:
            self.skipTest("PF4 pilot not on path")
        def fake(path, b=None):
            if path == "/api/tags":
                return {"models": [dict(name=p.MODEL, digest="test-only")]}
            req = json.loads(b["messages"][1]["content"])
            x = dict(action="ask", line="Когда?", note="Уточняю." if req["exercise"] else "")
            return dict(model=p.MODEL, done=True, message={"content": json.dumps(x)})

        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            p.run(out, fake)
            analysis = analyze_local_turns(
                load_turns_jsonl(out / "turns.jsonl"),
                progress=json.loads((out / "progress.json").read_text()),
                results=json.loads((out / "results.json").read_text()),
            ).to_dict()
            self.assertEqual(analysis["schema"], SCHEMA_LOCAL_ANALYSIS)
            self.assertTrue(analysis["independent"])
            self.assertEqual(analysis["n_valid"], 4)
            self.assertEqual(analysis["status"], "COMPLETE")
            self.assertNotIn("results_json_drift", analysis["warnings"])
            # pilot_report averages arm rates; primary D(B,A) is paired per seed.
            self.assertIsNotNone(analysis["comparisons"]["B_minus_A"]["delta_pp"])
            path = write_local_analysis(out)
            self.assertTrue(path.is_file())

    def test_partial_journal_bounds(self) -> None:
        seed = 47001
        order = deck(seed)
        rows = []
        call = 1
        for week in range(1, 9):
            eid = order[week - 1]
            rows.append(
                _turn(
                    seed=seed,
                    arm="A",
                    week=week,
                    call=call,
                    event_id=eid,
                    action=target_for_event(eid),
                    note="n" if week < 5 else "",
                )
            )
            call += 1
        out = analyze_local_turns(rows, progress=dict(state="RUNNING", reserved=call - 1)).to_dict()
        self.assertEqual(out["n_valid"], 0)
        self.assertEqual(out["status"], "PARTIAL")
        bounds = out["comparisons"]["B_minus_A"]["bounds_pp"]
        self.assertIsNotNone(bounds[0])
        self.assertIsNotNone(bounds[1])


if __name__ == "__main__":
    unittest.main()