"""Spatial protocol reducer tests (PF2 §4)."""

from __future__ import annotations

import math
import unittest

from psyforge.spatial.models import SpatialCommand
from psyforge.spatial.reducer import branch_state_copy, initial_objects, reduce_step, replay_objects
from psyforge.spatial.state import default_floor_zones

# Standing layout aligned with PsyForgeWhite reset_lab (x, z).
POSES = (
    (-2.51, -0.69),
    (-0.25, 0.46),
    (2.42, -0.92),
)


def _cmd(**kwargs) -> SpatialCommand:
    return SpatialCommand(
        op=kwargs["op"],
        object_id=kwargs.get("object_id"),
        target=kwargs.get("target"),
    )


def _with_actor_at(
    poses: tuple[tuple[float, float], ...], actor: str, xz: tuple[float, float]
) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    idx = {"mother": 0, "self": 1, "brother": 2}[actor]
    rows = list(poses)
    rows[idx] = xz
    return tuple(rows)  # type: ignore[return-value]


def _take_cube(poses=POSES):
    return reduce_step(
        initial_objects(),
        tick=5,
        actor="self",
        command=_cmd(op="take", object_id="cube"),
        figure_xz=poses,
        dt=10.0,
    )


class TestSpatialReducer(unittest.TestCase):
    def test_noop_accepted_empty_path(self):
        out = reduce_step(
            initial_objects(),
            tick=2,
            actor="self",
            command=_cmd(op="noop"),
            figure_xz=POSES,
        )
        self.assertTrue(out.snapshot.result.accepted)
        self.assertEqual(out.snapshot.action.op, "noop")
        self.assertEqual(out.snapshot.path, ())
        self.assertEqual(out.objects, initial_objects())

    def test_sitting_only_noop(self):
        out = reduce_step(
            initial_objects(),
            tick=9,
            actor="client",
            command=_cmd(op="move", target=(0.0, 0.0)),
            figure_xz=POSES,
        )
        self.assertFalse(out.snapshot.result.accepted)
        self.assertEqual(out.snapshot.result.code, "sitting_only_noop")

    def test_take_updates_held_by(self):
        out = _take_cube()
        self.assertTrue(out.snapshot.result.accepted, out.snapshot.result.code)
        cube = next(o for o in out.objects if o.id == "cube")
        self.assertEqual(cube.held_by, "self")
        self.assertTrue(out.snapshot.path)

    def test_put_requires_zone(self):
        take = _take_cube()
        held = take.objects
        poses = _with_actor_at(POSES, "self", take.walk_target)
        bad = reduce_step(
            held,
            tick=8,
            actor="self",
            command=_cmd(op="put", object_id="cube", target=(0.0, 0.0)),
            figure_xz=poses,
        )
        self.assertFalse(bad.snapshot.result.accepted)
        self.assertEqual(bad.snapshot.result.code, "zone_not_allowed")

        z = default_floor_zones()[0]
        good = reduce_step(
            held,
            tick=8,
            actor="self",
            command=_cmd(op="put", object_id="cube", target=(z.x, z.z)),
            figure_xz=poses,
            dt=10.0,
        )
        self.assertTrue(good.snapshot.result.accepted, good.snapshot.result.code)
        cube = next(o for o in good.objects if o.id == "cube")
        self.assertIsNone(cube.held_by)

    def test_ownership_only_via_put(self):
        held = _take_cube().objects
        steal = reduce_step(
            held,
            tick=6,
            actor="brother",
            command=_cmd(op="take", object_id="cube"),
            figure_xz=POSES,
        )
        self.assertFalse(steal.snapshot.result.accepted)
        self.assertEqual(steal.snapshot.result.code, "already_held")

    def test_two_figure_handoff(self):
        s1 = _take_cube()
        poses_after_take = _with_actor_at(POSES, "self", s1.walk_target)
        z = default_floor_zones()[0]
        s2 = reduce_step(
            s1.objects,
            tick=8,
            actor="self",
            command=_cmd(op="put", object_id="cube", target=(z.x, z.z)),
            figure_xz=poses_after_take,
            dt=10.0,
        )
        self.assertTrue(s2.snapshot.result.accepted, s2.snapshot.result.code)
        s3 = reduce_step(
            s2.objects,
            tick=8,
            actor="brother",
            command=_cmd(op="take", object_id="cube"),
            figure_xz=poses_after_take,
            dt=10.0,
        )
        self.assertTrue(s3.snapshot.result.accepted, s3.snapshot.result.code)
        self.assertEqual(next(o for o in s3.objects if o.id == "cube").held_by, "brother")

    def test_reject_does_not_mutate(self):
        before = initial_objects()
        after = reduce_step(
            before,
            tick=3,
            actor="self",
            command=_cmd(op="move", target=(2.9, 1.4)),
            figure_xz=POSES,
            dt=0.01,
        )
        self.assertFalse(after.snapshot.result.accepted)
        self.assertEqual(after.objects, before)

    def test_path_detour_has_intermediate_point(self):
        blocked_poses = (
            (0.5, 0.0),
            (-0.25, 0.46),
            POSES[2],
        )
        z = default_floor_zones()[1]
        out = reduce_step(
            initial_objects(),
            tick=6,
            actor="self",
            command=_cmd(op="move", target=(z.x, z.z)),
            figure_xz=blocked_poses,
            dt=15.0,
        )
        self.assertTrue(out.snapshot.result.accepted, out.snapshot.result.code)
        self.assertGreaterEqual(len(out.snapshot.path), 2)

    def test_path_blocked_near_seated_client(self):
        out = reduce_step(
            initial_objects(),
            tick=6,
            actor="self",
            command=_cmd(op="move", target=(-3.0, 1.5)),
            figure_xz=POSES,
            dt=10.0,
        )
        self.assertFalse(out.snapshot.result.accepted)
        self.assertEqual(out.snapshot.result.code, "path_blocked")

    def test_turn_budget_blocks_long_walk(self):
        out = reduce_step(
            initial_objects(),
            tick=6,
            actor="self",
            command=_cmd(op="move", target=(2.5, 1.4)),
            figure_xz=POSES,
            dt=0.05,
        )
        self.assertFalse(out.snapshot.result.accepted)
        self.assertEqual(out.snapshot.result.code, "path_too_long")

    def test_branches_independent(self):
        a = branch_state_copy(initial_objects())
        b = branch_state_copy(initial_objects())
        a = _take_cube().objects
        self.assertEqual(b, initial_objects())
        self.assertNotEqual(a, b)

    def test_repeat_same_decision(self):
        cmd = _cmd(op="noop")
        o1 = reduce_step(
            initial_objects(), tick=2, actor="self", command=cmd, figure_xz=POSES
        )
        o2 = reduce_step(
            initial_objects(), tick=2, actor="self", command=cmd, figure_xz=POSES
        )
        self.assertEqual(o1, o2)

    def test_return_to_initial_via_replay(self):
        steps = []
        z = default_floor_zones()[0]
        target = (z.x, z.z)
        take = _take_cube()
        poses_after_take = _with_actor_at(POSES, "self", take.walk_target)
        steps.append(("self", _cmd(op="take", object_id="cube"), POSES))
        put = reduce_step(
            take.objects,
            tick=8,
            actor="self",
            command=_cmd(op="put", object_id="cube", target=target),
            figure_xz=poses_after_take,
            dt=10.0,
        )
        self.assertTrue(put.snapshot.result.accepted)
        steps.append(("self", _cmd(op="put", object_id="cube", target=target), poses_after_take))
        replay_objects(initial_objects(), steps)

    def test_invalid_command_validation(self):
        with self.assertRaises(Exception):
            SpatialCommand(op="move", object_id="cube", target=(0.0, 0.0))

    def test_nan_target_rejected_by_model(self):
        with self.assertRaises(Exception):
            SpatialCommand(op="move", object_id=None, target=(math.nan, 0.0))


if __name__ == "__main__":
    unittest.main()