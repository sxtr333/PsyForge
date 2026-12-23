"""Unit tests for psyforge.world."""
from __future__ import annotations

import hashlib
import unittest
from copy import deepcopy

from pfkit.contracts import Case, Decision, Pose, Record, SLOTS, View
from psyforge.world import WorldError, apply, make_case, observe, opening


def _fixture_case() -> Case:
    start = tuple(
        Pose(x=x, z=z, yaw=y, mood="ожидание")
        for x, z, y in [(-2.2, -0.6, 65), (0.0, 0.6, 0), (2.2, -0.6, -65)]
    )
    return Case(
        case_id="fixture-quiet",
        seed=42,
        mother_busy="18:00",
        brother_busy="19:00",
        start=start,
    )


def _intro(case: Case, branch: str) -> tuple[Record, ...]:
    a, b = opening(case, branch)
    return (a, b)


def _pass_decision(**kw) -> Decision:
    base = dict(
        action="pass",
        slot=None,
        line="Пока послушаю",
        mood="ожидание",
        dx=0.0,
        dz=0.0,
        yaw=0.0,
    )
    base.update(kw)
    return Decision(**base)


class MakeCaseTests(unittest.TestCase):
    def test_seed_derives_busy_slots(self):
        digest = hashlib.sha256(b"quiet-v1/7").digest()
        case = make_case(7)
        self.assertEqual(case.case_id, "quiet-7")
        self.assertEqual(case.mother_busy, SLOTS[digest[0] % 4])
        self.assertEqual(case.brother_busy, SLOTS[digest[1] % 4])

    def test_busy_slot_index_order_invariant(self):
        seed = 99
        digest = hashlib.sha256(f"quiet-v1/{seed}".encode()).digest()
        i_mother, i_brother = digest[0] % 4, digest[1] % 4
        case = make_case(seed)
        # Compute brother before mother — same slots.
        brother_first = (SLOTS[i_brother], SLOTS[i_mother])
        self.assertEqual((case.mother_busy, case.brother_busy), (SLOTS[i_mother], SLOTS[i_brother]))
        self.assertEqual(case.brother_busy, brother_first[0] if i_brother == i_mother else SLOTS[i_brother])


class OpeningObserveTests(unittest.TestCase):
    def test_opening_public_equal_across_branches(self):
        case = _fixture_case()
        pub_a = tuple(r.public for r in opening(case, "A"))
        pub_b = tuple(r.public for r in opening(case, "B"))
        self.assertEqual(pub_a, pub_b)

    def test_view_matches_example_shape(self):
        case = _fixture_case()
        past = _build_branch_b_prefix(case)
        view = observe(case, "B", past)
        self.assertIsInstance(view, View)
        self.assertEqual(view.tick, 3)
        self.assertEqual(view.actor, "mother")
        self.assertEqual(view.allowed, ("disclose", "pass"))
        self.assertEqual(view.own_busy, "18:00")
        self.assertEqual(len(view.history), 3)
        self.assertEqual(view.memory, ())

    def test_observe_rejects_complete_branch(self):
        case = _fixture_case()
        past = _full_branch_a(case)
        with self.assertRaises(WorldError):
            observe(case, "A", past)

    def test_observe_rejects_branch_mix(self):
        case = _fixture_case()
        past_a = _full_branch_a(case)
        with self.assertRaises(WorldError):
            observe(case, "B", past_a)

    def test_wrong_actor_in_past_rejected(self):
        case = _fixture_case()
        r0, r1 = opening(case, "A")
        bad = Record(
            branch="A",
            public=r0.public.model_copy(update={"actor": "psych"}),
            raw=r0.raw,
            source="intro",
        )
        with self.assertRaises(WorldError):
            observe(case, "A", (bad, r1))


def _build_branch_b_prefix(case: Case) -> tuple[Record, ...]:
    past = list(_intro(case, "B"))
    past.append(
        apply(
            case,
            "B",
            tuple(past),
            Decision(
                action="ask",
                slot=None,
                line="Когда вы заняты?",
                mood="интерес",
                dx=0.0,
                dz=0.0,
                yaw=-40.0,
            ),
            "mock",
        )
    )
    return tuple(past)


def _play(case: Case, branch: str, decisions: tuple[Decision, ...]) -> tuple[Record, ...]:
    past: list[Record] = list(_intro(case, branch))
    for d in decisions:
        past.append(apply(case, branch, tuple(past), d, "mock"))
    return tuple(past)


def _full_branch_a(case: Case) -> tuple[Record, ...]:
    return _play(
        case,
        "A",
        (
            Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
            Decision(action="disclose", slot="18:00", line="x", mood="ожидание", dx=0.2, dz=0.0, yaw=60.0),
            _pass_decision(dx=-0.2, yaw=-60.0),
            Decision(action="offer", slot="19:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=40.0),
            Decision(action="accept", slot="19:00", line="x", mood="радость", dx=0.2, dz=0.0, yaw=60.0),
            Decision(action="reject", slot="19:00", line="x", mood="напряжение", dx=0.0, dz=0.0, yaw=0.0),
            Decision(action="say", slot=None, line="Услышал.", mood="ожидание", dx=0.0, dz=0.0, yaw=0.0),
            Decision(action="say", slot=None, line="Вопрос?", mood="ожидание", dx=0.0, dz=0.0, yaw=0.0),
        ),
    )


class ApplySemanticsTests(unittest.TestCase):
    def test_impossible_accept_while_busy(self):
        case = _fixture_case()
        past = _play(
            case,
            "B",
            (
                Decision(action="ask", slot=None, line="?", mood="интерес", dx=0.0, dz=0.0, yaw=-40.0),
                Decision(action="disclose", slot="18:00", line="x", mood="ожидание", dx=0.2, dz=0.0, yaw=60.0),
                Decision(action="disclose", slot="19:00", line="x", mood="ожидание", dx=-0.2, dz=0.0, yaw=-60.0),
                Decision(action="offer", slot="19:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=40.0),
                _pass_decision(),
            ),
        )
        bad = Decision(action="accept", slot="19:00", line="x", mood="радость", dx=0.0, dz=0.0, yaw=0.0)
        rec = apply(case, "B", past, bad, "mock")
        self.assertEqual(rec.public.action, "pass")
        self.assertEqual(rec.source, "fallback")
        self.assertIn("invalid_action", rec.flags)

    def test_wrong_disclose_slot_fallback(self):
        case = _fixture_case()
        past = tuple(_intro(case, "A")) + (
            apply(
                case,
                "A",
                _intro(case, "A"),
                Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
                "mock",
            ),
        )
        rec = apply(
            case,
            "A",
            past,
            Decision(action="disclose", slot="19:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=0.0),
            "mock",
        )
        self.assertEqual(rec.source, "fallback")

    def test_accept_unknown_final_hour(self):
        case = _fixture_case()
        past = _play(
            case,
            "A",
            (
                Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
                Decision(action="disclose", slot="18:00", line="x", mood="ожидание", dx=0.2, dz=0.0, yaw=60.0),
                _pass_decision(dx=-0.2, yaw=-60.0),
                Decision(action="offer", slot="19:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=40.0),
            ),
        )
        rec = apply(
            case,
            "A",
            past,
            Decision(action="accept", slot="20:00", line="x", mood="радость", dx=0.0, dz=0.0, yaw=0.0),
            "mock",
        )
        self.assertEqual(rec.public.action, "pass")
        self.assertEqual(rec.source, "fallback")

    def test_ask_action_on_branch_a_forbidden(self):
        case = _fixture_case()
        past = _intro(case, "A")
        rec = apply(
            case,
            "A",
            past,
            Decision(action="ask", slot=None, line="?", mood="интерес", dx=0.0, dz=0.0, yaw=0.0),
            "mock",
        )
        self.assertEqual(rec.source, "fallback")

    def test_first_sentence_only_for_say(self):
        case = _fixture_case()
        past = _full_branch_a(case)[:8]
        rec = apply(
            case,
            "A",
            past,
            Decision(
                action="say",
                slot=None,
                line="Первая фраза. Вторая не должна попасть.",
                mood="ожидание",
                dx=0.0,
                dz=0.0,
                yaw=0.0,
            ),
            "mock",
        )
        self.assertEqual(rec.public.line, "Первая фраза.")

    def test_explicit_fallback_source(self):
        case = _fixture_case()
        past = _intro(case, "A")
        d = Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0)
        rec = apply(case, "A", past, d, "fallback")
        self.assertEqual(rec.public.action, "pass")
        self.assertEqual(rec.raw, d)
        self.assertEqual(rec.source, "fallback")

    def test_inputs_not_mutated(self):
        case = _fixture_case()
        past = list(_intro(case, "A"))
        past_copy = deepcopy(past)
        case_dump = case.model_dump()
        apply(
            case,
            "A",
            tuple(past),
            Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
            "mock",
        )
        self.assertEqual(case.model_dump(), case_dump)
        self.assertEqual([r.model_dump() for r in past], [r.model_dump() for r in past_copy])


class MovementTests(unittest.TestCase):
    def test_zero_movement_allowed(self):
        case = _fixture_case()
        past = tuple(_intro(case, "A")) + (
            apply(
                case,
                "A",
                _intro(case, "A"),
                Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
                "mock",
            ),
        )
        before = past[-1].public.poses
        rec = apply(
            case,
            "A",
            past,
            Decision(
                action="disclose",
                slot="18:00",
                line="x",
                mood="ожидание",
                dx=0.0,
                dz=0.0,
                yaw=55.0,
            ),
            "mock",
        )
        self.assertNotIn("move_blocked", rec.flags)
        self.assertEqual(rec.public.poses[0].x, before[0].x)
        self.assertEqual(rec.public.poses[0].yaw, 55.0)

    def test_diagonal_step_blocked(self):
        case = _fixture_case()
        past = tuple(_intro(case, "A")) + (
            apply(
                case,
                "A",
                _intro(case, "A"),
                Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
                "mock",
            ),
        )
        rec = apply(
            case,
            "A",
            past,
            Decision(action="disclose", slot="18:00", line="x", mood="ожидание", dx=0.5, dz=0.5, yaw=60.0),
            "mock",
        )
        self.assertIn("move_blocked", rec.flags)
        self.assertAlmostEqual(rec.public.poses[0].x, past[-1].public.poses[0].x)

    def test_boundary_touch_allowed(self):
        case = _fixture_case()
        custom = case.model_copy(
            update={
                "start": (
                    Pose(x=-3.0, z=-0.6, yaw=65.0, mood="ожидание"),
                    case.start[1],
                    case.start[2],
                )
            }
        )
        past = tuple(_intro(custom, "A")) + (
            apply(
                custom,
                "A",
                _intro(custom, "A"),
                Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
                "mock",
            ),
        )
        rec = apply(
            custom,
            "A",
            past,
            Decision(action="disclose", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=60.0),
            "mock",
        )
        self.assertEqual(rec.public.poses[0].x, -3.0)
        self.assertNotIn("move_blocked", rec.flags)

    def test_segment_too_close_in_middle(self):
        from psyforge.world._engine import _apply_movement

        poses = (
            Pose(x=-1.0, z=0.0, yaw=0.0, mood="ожидание"),
            Pose(x=0.0, z=1.05, yaw=0.0, mood="ожидание"),
            Pose(x=2.5, z=0.0, yaw=0.0, mood="ожидание"),
        )
        decision = Decision(
            action="pass",
            slot=None,
            line="x",
            mood="ожидание",
            dx=0.12,
            dz=0.58,
            yaw=0.0,
        )
        new_poses, blocked = _apply_movement(poses, "mother", decision)
        self.assertTrue(blocked)
        self.assertEqual(new_poses[0].x, poses[0].x)
        self.assertEqual(new_poses[0].z, poses[0].z)

    def test_movement_does_not_change_other_mood(self):
        case = _fixture_case()
        past = tuple(_intro(case, "A")) + (
            apply(
                case,
                "A",
                _intro(case, "A"),
                Decision(action="offer", slot="18:00", line="x", mood="ожидание", dx=0.0, dz=0.0, yaw=-40.0),
                "mock",
            ),
        )
        rec = apply(
            case,
            "A",
            past,
            Decision(
                action="disclose",
                slot="18:00",
                line="x",
                mood="тревога",
                dx=0.2,
                dz=0.0,
                yaw=60.0,
            ),
            "mock",
        )
        self.assertEqual(rec.public.poses[1].mood, past[-1].public.poses[1].mood)


class VisibilityTests(unittest.TestCase):
    def test_mother_view_omits_brother_busy(self):
        case = _fixture_case()
        past = _build_branch_b_prefix(case)
        view = observe(case, "B", past)
        blob = view.model_dump_json()
        self.assertNotIn(case.brother_busy, blob)
        self.assertEqual(view.own_busy, case.mother_busy)


if __name__ == "__main__":
    unittest.main()