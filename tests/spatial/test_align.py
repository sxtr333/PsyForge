"""spatial_align maps model pass to offer on tick 2."""
from __future__ import annotations

import unittest

from pfkit.contracts import Decision

from psyforge import world
from psyforge.spatial_align import align_decision


class TestSpatialAlign(unittest.TestCase):
    def test_tick2_branch_a_offer(self) -> None:
        case = world.make_case(17)
        opening = world.opening(case, "A")
        wv = world.observe(case, "A", opening)
        raw = Decision(
            action="pass",
            slot=None,
            line="Жду куб.",
            mood="ожидание",
            dx=0.0,
            dz=0.0,
            yaw=0.0,
        )
        out = align_decision(case, "A", opening, wv, raw)
        self.assertEqual(out.action, "offer")
        self.assertIsNotNone(out.slot)


if __name__ == "__main__":
    unittest.main()