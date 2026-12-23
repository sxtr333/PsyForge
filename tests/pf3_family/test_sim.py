from __future__ import annotations

import unittest

from psyforge.family.sim import episode


class FamilySimTests(unittest.TestCase):
    def test_episode_302_mock(self) -> None:
        ep = episode(302)
        self.assertEqual(ep["case_id"], "family-v1-302")
        self.assertEqual(len(ep["days"]), 3)

    def test_counterexample_45(self) -> None:
        ep = episode(45)
        self.assertNotEqual(ep["a_day3_ok"], ep["b_day3_ok"])

    def test_no_memory_control(self) -> None:
        with_mem = episode(302, memory=True)
        without = episode(302, memory=False)
        self.assertEqual(with_mem["days"][0], without["days"][0])

    def test_reverse_order_same_a(self) -> None:
        forward = episode(10, reverse=False)
        rev = episode(10, reverse=True)
        self.assertEqual(forward["days"][2]["A"]["ok"], rev["days"][2]["A"]["ok"])