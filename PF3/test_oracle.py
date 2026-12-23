"""Run from the repo root: python -m unittest discover -s PF3 -p test_oracle.py"""

import json
import unittest
from itertools import product
from math import inf, nan

if __package__:
    from .oracle import aggregate, score_objects
else:
    from oracle import aggregate, score_objects


def rows(*pairs):
    return [dict(case_id=f"case-{i}", a=a, b=b) for i, (a, b) in enumerate(pairs)]


def score(**kw):
    state = dict(valid=True, held_by=None, cube_xz=(3, 4),
                 zones={"first": (0, 0, 5), "second": (-10, 0, 2)}, allowed=["first"])
    return score_objects(**(state | kw))


class Objects(unittest.TestCase):
    def test_exact_boundary_and_outside(self):
        self.assertEqual(score(), 1)
        self.assertEqual(score(cube_xz=(3, 4.000001)), 0)
        self.assertEqual(score(cube_xz=[-10, 0]), 0)
        self.assertEqual(score(cube_xz=[-10, 0], allowed=["first", "second"]), 1)

    def test_no_target_or_still_held(self):
        self.assertEqual(score(allowed=[]), 0)
        self.assertEqual(score(held_by="self"), 0)

    def test_valid_failure_vs_technical_failure(self):
        self.assertEqual(score(cube_xz=(8, 8)), 0)
        self.assertIsNone(score(valid=False, cube_xz=(8, 8)))
        self.assertIsNone(score(valid=False))
        self.assertIsNone(score(valid=False, held_by="self"))

    def test_malformed_even_in_unused_zone_or_failed_run(self):
        for changes in (
            dict(valid=1), dict(held_by=" "), dict(cube_xz=(1, 2, 3)),
            dict(cube_xz=(inf, 1)), dict(cube_xz=(1, nan)), dict(cube_xz=(True, 1)),
            dict(valid=False, cube_xz=(1, "2")), dict(cube_xz=(10**400, 0)),
            dict(zones={}), dict(zones={"first": (0, 0, 0)}),
            dict(zones={"first": (0, 0, 5), "bad": (0, 0, -1)}),
            dict(allowed=["missing"]), dict(allowed=["first", "first"]),
            dict(allowed="first"), dict(allowed=[[]]),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                score(**changes)

    def test_no_quiet_hour_leakage(self):
        pair = rows((score(held_by="self"), score()))[0]
        self.assertEqual(aggregate([pair])["delta_pp"], 100)
        pair.update(slot="18:00", action="accept", quiet_a=1, quiet_b=0, speaker="Я")
        self.assertEqual(aggregate([pair])["delta_pp"], 100)
        with self.assertRaises(TypeError):
            score(slot="18:00", action="accept")


class Pairs(unittest.TestCase):
    def test_complete_pairs(self):
        result = aggregate(rows((1, 0), (0, 1), (0, 1), (1, 1), (0, 0)))
        self.assertEqual(result, dict(
            n_total=5, n_valid=5, n_excluded=0, missing_a=0, missing_b=0,
            rate_a=0.4, rate_b=0.6, wins_a=1, wins_b=2, ties=2, delta_pp=20,
            bounds_pp=[20, 20]))
        json.dumps(result, allow_nan=False)

    def test_partial_pairs_use_known_half_for_bounds_only(self):
        result = aggregate(rows((0, 1), (1, None), (None, 0), (None, None)))
        self.assertEqual(result["bounds_pp"], [-50, 50])
        self.assertEqual(result["delta_pp"], 100)
        self.assertEqual(result["n_excluded"], 3)
        self.assertEqual((result["missing_a"], result["missing_b"]), (2, 2))
        self.assertEqual((result["rate_a"], result["rate_b"]), (0, 1))

    def test_empty_and_no_complete_pairs(self):
        for batch, bounds in (([], [None, None]), (rows((None, 1)), [0, 100]),
                              (rows((None, None)), [-100, 100])):
            result = aggregate(batch)
            self.assertEqual(result["n_valid"], 0)
            for key in ("rate_a", "rate_b", "delta_pp"):
                self.assertIsNone(result[key])
            self.assertEqual(result["bounds_pp"], bounds)

    def test_exhaustive_bounds_and_swap(self):
        for combo in product((0, 1, None), repeat=4):
            a, b, c, d = combo
            batch = rows((a, b), (c, d))
            result = aggregate(batch)
            swap = aggregate(rows((b, a), (d, c)))
            possible = [50*(j-i+l-k) for i,j,k,l in product(
                *[(0, 1) if x is None else (x,) for x in combo])]
            self.assertEqual(result["bounds_pp"], [min(possible), max(possible)])
            self.assertEqual(swap["bounds_pp"], [-max(possible), -min(possible)])
            self.assertEqual(swap["wins_b"], result["wins_a"])
            self.assertEqual(swap["rate_a"], result["rate_b"])
            self.assertEqual(aggregate(batch[::-1]), result)
            if result["n_valid"]:
                self.assertEqual(swap["delta_pp"], -result["delta_pp"])

    def test_reject_duplicate_and_bad_rows(self):
        for batch in (None, [None], [dict(case_id="", a=0, b=1)],
                      [dict(case_id="id", a=None)], rows((1, 0))*2,
                      rows((2, 0)), rows((True, 1)), rows((1, "0")), rows((0, 0.0))):
            with self.subTest(batch=batch), self.assertRaises(ValueError):
                aggregate(batch)


if __name__ == "__main__":
    unittest.main()
