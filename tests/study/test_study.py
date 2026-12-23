"""Unit tests for psyforge.study."""
from __future__ import annotations

import unittest
from pathlib import Path

from pfkit.contracts import (
    ORDER,
    Branch,
    Case,
    Decision,
    Pair,
    Pose,
    Public,
    Record,
    Slot,
)
from psyforge.study import score, summarize

ROOT = Path(__file__).resolve().parents[2]
PAIR_PATH = ROOT / "pfkit" / "examples" / "pair.json"

START = tuple(
    Pose(x=x, z=z, yaw=y, mood="ожидание")
    for x, z, y in [(-2.2, -0.6, 65.0), (0.0, 0.6, 0.0), (2.2, -0.6, -65.0)]
)


def _decision(action, slot, line="x", mood="ожидание") -> Decision:
    return Decision(
        action=action,
        slot=slot,
        line=line,
        mood=mood,
        dx=0.0,
        dz=0.0,
        yaw=0.0,
    )


def _minimal_branch(
    branch: Branch,
    *,
    final: Slot,
    mother_ok: bool,
    brother_ok: bool,
    tick2: tuple[str, Slot | None] = ("ask", None),
    fallback_tick: int | None = None,
) -> tuple[Record, ...]:
    m_act = "accept" if mother_ok else "reject"
    b_act = "accept" if brother_ok else "reject"
    script: list[tuple[str, Slot | None, str]] = [
        ("say", None, "intro client"),
        ("say", None, "intro psych"),
        (tick2[0], tick2[1], "tick2"),
        ("disclose", "18:00", "m busy"),
        ("disclose", "19:00", "b busy"),
        ("offer", final, f"offer {final}"),
        (m_act, final, "mother"),
        (b_act, final, "brother"),
        ("say", None, "client"),
        ("say", None, "psych"),
    ]
    records: list[Record] = []
    poses = START
    for tick, (action, slot, line) in enumerate(script):
        actor = ORDER[tick]
        source = "intro" if tick < 2 else "mock"
        if fallback_tick is not None and tick == fallback_tick:
            source = "fallback"
        public = Public(
            tick=tick,
            actor=actor,
            action=action,
            slot=slot,
            line=line,
            poses=poses,
        )
        records.append(
            Record(
                branch=branch,
                public=public,
                raw=_decision(action, slot, line),
                source=source,
            )
        )
    return tuple(records)


def _case(case_id: str = "case-1") -> Case:
    return Case(
        case_id=case_id,
        seed=1,
        mother_busy="18:00",
        brother_busy="19:00",
        start=START,
    )


class FixtureTests(unittest.TestCase):
    def test_reference_pair(self) -> None:
        pair = Pair.model_validate_json(PAIR_PATH.read_bytes())
        self.assertIs(score(pair.case, pair.a), False)
        self.assertIs(score(pair.case, pair.b), True)
        out = summarize((pair,))
        self.assertEqual(out["n_total"], 1)
        self.assertEqual(out["n_valid"], 1)
        self.assertEqual(out["n_excluded"], 0)
        self.assertEqual(out["missing_a"], 0)
        self.assertEqual(out["missing_b"], 0)
        self.assertEqual(out["rate_a"], 0.0)
        self.assertEqual(out["rate_b"], 1.0)
        self.assertEqual(out["delta_pp"], 100.0)
        self.assertEqual(out["wins_b"], 1)
        self.assertEqual(out["wins_a"], 0)
        self.assertEqual(out["ties"], 0)
        row = out["cases"][0]
        self.assertEqual(row["case_id"], "fixture-quiet")
        self.assertEqual(row["a"], False)
        self.assertEqual(row["b"], True)
        self.assertEqual(row["delta"], 1)


class OutcomeTests(unittest.TestCase):
    def test_reverse_effect(self) -> None:
        case = _case("rev")
        a = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True)
        b = _minimal_branch("B", final="20:00", mother_ok=False, brother_ok=False)
        pair = Pair(case=case, a=a, b=b)
        out = summarize((pair,))
        self.assertEqual(out["delta_pp"], -100.0)
        self.assertEqual(out["wins_a"], 1)

    def test_both_fail_tie(self) -> None:
        case = _case("tie-fail")
        rec = _minimal_branch("A", final="20:00", mother_ok=False, brother_ok=False)
        pair = Pair(case=case, a=rec, b=rec)
        out = summarize((pair,))
        self.assertEqual(out["delta_pp"], 0.0)
        self.assertEqual(out["ties"], 1)

    def test_both_success_tie(self) -> None:
        case = _case("tie-win")
        rec = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True)
        pair = Pair(case=case, a=rec, b=rec)
        out = summarize((pair,))
        self.assertEqual(out["rate_a"], 1.0)
        self.assertEqual(out["rate_b"], 1.0)
        self.assertEqual(out["ties"], 1)

    def test_different_hour_not_success(self) -> None:
        case = _case("diff-hour")
        rows = list(_minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True))
        rows[6] = rows[6].model_copy(
            update={
                "public": rows[6].public.model_copy(
                    update={"action": "accept", "slot": "21:00"}
                )
            }
        )
        self.assertIs(score(case, tuple(rows)), False)

    def test_pass_on_mother(self) -> None:
        case = _case("pass-m")
        rows = list(_minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True))
        rows[6] = rows[6].model_copy(
            update={
                "public": rows[6].public.model_copy(
                    update={"action": "pass", "slot": None}
                )
            }
        )
        self.assertIs(score(case, tuple(rows)), False)

    def test_hidden_busy_accept_not_success(self) -> None:
        case = _case("hidden")
        rows = list(_minimal_branch("A", final="19:00", mother_ok=True, brother_ok=True))
        self.assertIs(score(case, tuple(rows)), False)

    def test_busy_final_slot_offer_fails(self) -> None:
        case = _case("busy-offer")
        rec = _minimal_branch("A", final="18:00", mother_ok=True, brother_ok=True)
        self.assertIs(score(case, rec), False)


class MissingTests(unittest.TestCase):
    def test_fallback_one_branch(self) -> None:
        case = _case("fb-a")
        a = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True, fallback_tick=3)
        b = _minimal_branch("B", final="20:00", mother_ok=True, brother_ok=True)
        out = summarize((Pair(case=case, a=a, b=b),))
        self.assertEqual(out["n_valid"], 0)
        self.assertEqual(out["n_excluded"], 1)
        self.assertEqual(out["missing_a"], 1)
        self.assertEqual(out["missing_b"], 0)
        self.assertIsNone(out["rate_a"])
        self.assertIsNone(out["delta_pp"])
        self.assertIsNone(out["cases"][0]["delta"])

    def test_fallback_both(self) -> None:
        case = _case("fb-both")
        a = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True, fallback_tick=2)
        b = _minimal_branch("B", final="20:00", mother_ok=True, brother_ok=True, fallback_tick=5)
        out = summarize((Pair(case=case, a=a, b=b),))
        self.assertEqual(out["missing_a"], 1)
        self.assertEqual(out["missing_b"], 1)

    def test_empty_input(self) -> None:
        out = summarize(())
        self.assertEqual(out["n_total"], 0)
        self.assertIsNone(out["rate_a"])
        self.assertEqual(out["cases"], [])

    def test_duplicate_case_id(self) -> None:
        case = _case("dup")
        rec = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True)
        pair = Pair(case=case, a=rec, b=rec)
        with self.assertRaises(ValueError):
            summarize((pair, pair))


class StructureTests(unittest.TestCase):
    def test_shuffled_ticks_sorted(self) -> None:
        case = _case("shuffle")
        rec = list(_minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True))
        shuffled = [rec[3], rec[0], rec[5], rec[1], rec[7], rec[2], rec[9], rec[4], rec[6], rec[8]]
        self.assertIs(score(case, tuple(shuffled)), True)

    def test_wrong_length(self) -> None:
        case = _case("short")
        rec = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True)[:9]
        with self.assertRaises(ValueError):
            score(case, rec)


class ManualMixedExample(unittest.TestCase):
    """Independent hand-built series with skips; checks denominator and A/B swap."""

    def test_manual_mixed_and_swap(self) -> None:
        case0 = _case("m0")
        case1 = _case("m1")
        ok = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True)
        bad = _minimal_branch("A", final="20:00", mother_ok=False, brother_ok=True)
        fb = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True, fallback_tick=6)

        pairs = (
            Pair(case=case0, a=bad, b=ok),
            Pair(case=case1, a=ok, b=fb),
        )
        out = summarize(pairs)
        self.assertEqual(out["n_total"], 2)
        self.assertEqual(out["n_valid"], 1)
        self.assertEqual(out["n_excluded"], 1)
        self.assertEqual(out["missing_a"], 0)
        self.assertEqual(out["missing_b"], 1)
        self.assertEqual(out["rate_a"], 0.0)
        self.assertEqual(out["rate_b"], 1.0)
        self.assertEqual(out["delta_pp"], 100.0)

        swapped = summarize(
            (
                Pair(case=_case("s0"), a=ok, b=bad),
            )
        )
        self.assertEqual(swapped["delta_pp"], -100.0)


if __name__ == "__main__":
    unittest.main()