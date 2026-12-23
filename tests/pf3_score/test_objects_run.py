"""C1: objects scoring from spatial archives."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "PF3"))

from oracle import score_objects as oracle_score  # noqa: E402

from psyforge.lab.objects import make_objects_case, make_final_snapshot, cube_xyz_in_zone
from psyforge.lab.objects import ObjectsBranchOutcome, score_objects
from psyforge.study.objects_run import (
    pair_from_spatial_document,
    pair_result_from_directory,
    write_analysis_sidecar,
)
from psyforge.spatial_io.io import parse_document


class ObjectsRunTests(unittest.TestCase):
    def test_run_23_sidecar(self) -> None:
        run = ROOT / "runs" / "local-objects-23"
        if not (run / "spatial.json").is_file():
            self.skipTest("missing local-objects-23")
        res = pair_result_from_directory(run)
        self.assertEqual(res["scenario_version"], "objects-v1")
        self.assertIsNone(res["a"])
        self.assertIs(res["b"], False)
        self.assertIn("fallback", res["reason_a"])
        self.assertIn("критерий", res["reason_b"] or "")

    def test_dialogue_independent_of_spatial_outcome(self) -> None:
        case = make_objects_case(7)
        shared = case.shared_zone_ids[0]
        snap = make_final_snapshot(
            tick=9,
            cube_xyz=cube_xyz_in_zone(case, shared, success=True),
            held_by=None,
            zone_id_for_put=shared,
        )
        branch = ObjectsBranchOutcome(final_snapshot=snap, spatial_steps=2)
        self.assertTrue(score_objects(case, branch))

    def test_oracle_parity_on_projection(self) -> None:
        case = make_objects_case(11)
        shared = case.shared_zone_ids[0]
        snap = make_final_snapshot(
            tick=9,
            cube_xyz=cube_xyz_in_zone(case, shared, success=True),
            held_by=None,
            zone_id_for_put=shared,
        )
        cube = next(o for o in snap.objects if o.id == "cube")
        from psyforge.spatial.state import PUT_ZONE_RADIUS

        zones = {z.id: (z.x, z.z, PUT_ZONE_RADIUS) for z in case.zones}
        oracle = oracle_score(
            valid=True,
            held_by=cube.held_by,
            cube_xz=(cube.xyz[0], cube.xyz[2]),
            zones=zones,
            allowed=list(case.shared_zone_ids),
        )
        branch = ObjectsBranchOutcome(final_snapshot=snap)
        prod = score_objects(case, branch)
        self.assertEqual(bool(prod), bool(oracle))


if __name__ == "__main__":
    unittest.main()