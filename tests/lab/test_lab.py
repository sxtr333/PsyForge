"""Tests for psyforge.lab (SPEC §6, G8)."""

from __future__ import annotations

import unittest

from pfkit.contracts import Pair
from psyforge import study
from psyforge.lab import (
    HOLDOUT_SEEDS,
    SYNTH_DEV_SEEDS,
    default_hypothesis,
    episode_view_command,
    exclusion_label,
    make_objects_case,
    score_objects,
    summarize_objects,
    summarize_with_swap_check,
    validate_seed_sets,
)
from psyforge.lab.objects import (
    ObjectsBranchOutcome,
    ObjectsPair,
    score_objects_alternate_rules,
)
from psyforge.lab.synthetic import synthetic_objects_pair
from tests.study.test_study import _case, _minimal_branch


class SeedCalendarTests(unittest.TestCase):
    def test_disjoint_dev_holdout(self) -> None:
        validate_seed_sets()
        self.assertEqual(len(SYNTH_DEV_SEEDS), 20)
        self.assertEqual(len(HOLDOUT_SEEDS), 20)
        self.assertFalse(set(SYNTH_DEV_SEEDS) & set(HOLDOUT_SEEDS))

    def test_hypothesis_has_falsifier(self) -> None:
        hypo = default_hypothesis()
        self.assertIn("falsifier", hypo)
        self.assertIn("not_claimed", hypo)


class QuietSwapTests(unittest.TestCase):
    def test_ab_swap_sign(self) -> None:
        case = _case("swap")
        ok = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True)
        bad = _minimal_branch("A", final="20:00", mother_ok=False, brother_ok=True)
        pair = Pair(case=case, a=bad, b=ok)
        out = summarize_with_swap_check((pair,))
        self.assertEqual(out["delta_pp"], 100.0)
        self.assertEqual(out["ab_swap_delta_pp"], -100.0)
        self.assertTrue(out["ab_swap_sign_ok"])

    def test_zero_denominator_preserved(self) -> None:
        case = _case("fb")
        fb = _minimal_branch("A", final="20:00", mother_ok=True, brother_ok=True, fallback_tick=3)
        out = summarize_with_swap_check((Pair(case=case, a=fb, b=fb),))
        self.assertIsNone(out["delta_pp"])
        self.assertIsNone(out["ab_swap_delta_pp"])
        self.assertTrue(out["ab_swap_sign_ok"])
        plain = study.summarize((Pair(case=case, a=fb, b=fb),))
        self.assertEqual(plain["n_valid"], 0)


class ObjectsMetricTests(unittest.TestCase):
    def test_shared_zone_guaranteed(self) -> None:
        for seed in (1, 2, 99, 5000):
            case = make_objects_case(seed)
            self.assertTrue(case.shared_zone_ids)

    def test_cube_success_in_shared_zone(self) -> None:
        pair = synthetic_objects_pair(42)
        sa = score_objects(pair.case, pair.a)
        sb = score_objects(pair.case, pair.b)
        self.assertIsInstance(sa, bool)
        self.assertIsInstance(sb, bool)
        self.assertNotEqual(sa, sb)

    def test_fallback_excluded_with_label(self) -> None:
        case = make_objects_case(7)
        branch = ObjectsBranchOutcome(fallback=True, final_snapshot=None)
        self.assertIsNone(score_objects(case, branch))
        out = summarize_objects((ObjectsPair(case=case, a=branch, b=branch),))
        self.assertEqual(out["n_valid"], 0)
        reason = out["cases"][0]["exclusion_reasons"][0]
        self.assertEqual(reason, exclusion_label("fallback"))

    def test_summarize_delta_pp_and_swap(self) -> None:
        pair = synthetic_objects_pair(101)
        out = summarize_objects((pair,))
        self.assertEqual(out["n_total"], 1)
        self.assertEqual(out["n_valid"], 1)
        self.assertIsNotNone(out["delta_pp"])
        flipped = summarize_objects((ObjectsPair(case=pair.case, a=pair.b, b=pair.a),))
        if out["delta_pp"] is not None and flipped["delta_pp"] is not None:
            self.assertEqual(out["delta_pp"], -flipped["delta_pp"])

    def test_route_mismatch_excludes(self) -> None:
        pair = synthetic_objects_pair(5)
        pair = pair.model_copy(
            update={
                "routes_fingerprint_a": "aa",
                "routes_fingerprint_b": "bb",
            }
        )
        out = summarize_objects((pair,))
        self.assertEqual(out["n_valid"], 0)
        reasons = out["cases"][0]["exclusion_reasons"]
        self.assertTrue(any("маршрут" in r for r in reasons))

    def test_alternate_world_rules_counterexample(self) -> None:
        pair = synthetic_objects_pair(88)
        primary = score_objects(pair.case, pair.b)
        alt = score_objects_alternate_rules(pair.case, pair.b)
        self.assertIsNotNone(primary)
        self.assertIsNotNone(alt)


class EpisodeViewTests(unittest.TestCase):
    def test_view_command_format(self) -> None:
        cmd = episode_view_command("objects-42")
        self.assertIn("objects-42", cmd)
        self.assertIn("replay", cmd)
        self.assertIn("--viewer white", cmd)


if __name__ == "__main__":
    unittest.main()