"""Replay LOCAL-v1.1 fixture artifacts without Qwen, network, or a historical RUN."""
from __future__ import annotations

import importlib
import json
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

from PF4 import pilot
from psyforge.godot import find_godot
from psyforge.pf4.lab_launch import _local_records
from psyforge.pf4.paths import ROOT
from psyforge.pf4.pf150_local import ARMS, SEEDS, load_local_v11

# The pilot is a standalone CLI that uses an adjacent module named "work".
# Bind that import during test setup without changing the shipped CLI or sys.path.
with patch.dict("sys.modules", {"work": importlib.import_module("PF150.work")}):
    runner = importlib.import_module("PF150.local")


class LocalV11Tests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "local-v11"

    def generate(self, *, reject: set[int] = frozenset(), stop_after: int = 100,
                 uncertain: int | None = None, prior: int = 23,
                 wrong_action: set[int] = frozenset()) -> str:
        """Use the actual file writer with a fake transport and bounded clock."""
        calls = 0

        def fake(path, request=None):
            nonlocal calls
            if path == "/api/tags":
                return {"models": [{"name": pilot.MODEL, "digest": "fixture"}]}
            if path != "/api/chat":
                raise AssertionError(path)
            calls += 1
            if calls == uncertain:
                raise TimeoutError("fixture")
            body = json.loads(request["messages"][1]["content"])
            target = next(action for _, prompt, action in pilot.TASKS if prompt == body["event"])
            reply = {"line": f"Фактическая запись #{calls}: <b>текст</b>.", "action": target,
                     "note": "Короткая заметка" if body["exercise"] else ""}
            if calls in wrong_action:
                reply["action"] = "defer"
            raw = '{"line":"x","line":"y","action":"ask","note":"n"}' if calls in reject else json.dumps(
                reply, ensure_ascii=False
            )
            return {"model": pilot.MODEL, "done": True, "done_reason": "stop", "message": {"content": raw}}

        diag = {"safe_to_budget": True, "reserved": 23, "previous_hash": "fixture"}
        return runner.perform(self.path, diag, prior, fake, lambda: calls < stop_after)

    def load(self) -> dict:
        with patch.object(pilot, "call", side_effect=AssertionError("unexpected network call")):
            return load_local_v11(self.path)

    def read(self, ref: str):
        return json.loads((self.path / ref).read_text(encoding="utf-8"))

    def write(self, ref: str, data) -> None:
        (self.path / ref).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def set_progress_state(self, state: str) -> None:
        data = self.read("progress.json")
        data["state"] = state
        self.write("progress.json", data)

    @staticmethod
    def ep(exp: dict, arm: str = "C", step: int = 1, seed: int = SEEDS[0]) -> dict:
        return next(ep for ep in exp["episodes"] if (ep["seed"], ep["arm"], ep["step"]) == (seed, arm, step))

    def test_absence_yields_diagnostic_slots_without_creating_log(self) -> None:
        exp = self.load()
        self.assertFalse(self.path.exists())
        self.assertEqual(exp["status"], "NOT_STARTED")
        self.assertEqual(len(exp["episodes"]), 48)
        self.assertEqual(exp["comparison"]["denominator"], 0)
        self.assertIsNone(exp["reserved"])
        for ep in exp["episodes"]:
            self.assertEqual(ep["status"], "missing")
            self.assertIsNone(ep["raw"])
            self.assertIsNone(ep["event_id"])
            self.assertIsNone(ep["match"])

    def test_complete_replays_original_order_exact_text_and_only_test_week_metrics(self) -> None:
        self.assertEqual(self.generate(wrong_action={1, 21, 22}), "COMPLETE")
        with patch.object(pilot, "validate", wraps=pilot.validate) as original:
            exp = self.load()
            self.assertEqual(original.call_count, 48)
        self.assertEqual(exp["status"], "COMPLETE")
        self.assertEqual(exp["warnings"], [])
        self.assertEqual(exp["counters"]["reserved"], 48)
        self.assertEqual(exp["complete_seeds"], list(SEEDS))
        self.assertEqual(exp["comparison"]["denominator"], 8)
        self.assertEqual(exp["comparison"]["matches"], {"C": 8, "A": 8, "B": 6})
        self.assertEqual(exp["delta_ba"], -25)
        self.assertIsNone(exp["comparison"]["human_evaluation"])
        for arm in ARMS:
            self.assertEqual(exp["weekly"][arm][:4], [None] * 4)
        self.assertEqual([self.ep(exp, a, seed=SEEDS[1])["call"] for a in ARMS], [41, 25, 33])
        ep = self.ep(exp)
        source = self.read(ep["attempt_ref"])
        self.assertEqual(ep["raw"], source["raw"])
        self.assertEqual(ep["response_text"], "Фактическая запись #1: <b>текст</b>.")
        self.assertEqual(ep["event_id"], pilot.deck(SEEDS[0])[0])
        self.assertEqual((ep["partner"], ep["prompt_visible"]), pilot.TASKS[ep["event_id"]][:2])
        self.assertEqual(ep["match"], 0)  # Accepted, but not a match; training spot does not affect scores.
        self.assertEqual((self.ep(exp, step=8)["frame_from"], self.ep(exp, step=8)["frame_to"]), (14, 15))

    def test_projection_is_read_only_and_compatible_with_lab_records(self) -> None:
        self.assertEqual(self.generate(stop_after=2), "CLOCK_STOP")
        snapshot = {p.relative_to(self.path): p.read_bytes() for p in self.path.rglob("*") if p.is_file()}
        exp = self.load()
        records = _local_records(exp)
        first = self.ep(exp)
        self.assertEqual(records[str(SEEDS[0])]["branches"]["C"][1]["line"], first["response_text"])
        empty = records[str(SEEDS[0])]["branches"]["C"][5]
        self.assertEqual((empty["line"], empty["action"]), ("", None))
        self.assertEqual({p.relative_to(self.path): p.read_bytes() for p in self.path.rglob("*") if p.is_file()},
                         snapshot)

    def test_rejected_then_accepted_keeps_both_attempts_but_counts_one_turn(self) -> None:
        self.assertEqual(self.generate(reject={1}), "COMPLETE")
        exp = self.load()
        first = self.ep(exp)
        self.assertEqual(first["status"], "valid")
        self.assertEqual(first["call"], 2)
        self.assertEqual([row["state"] for row in first["attempts"]], ["rejected", "accepted"])
        self.assertEqual(first["attempts"][0]["reason"], "duplicate_key")
        self.assertEqual(exp["warnings"], [])
        self.assertEqual(exp["counters"]["logged"], 49)
        self.assertEqual(exp["counters"]["reserved"], 49)
        self.assertEqual(exp["invalid_calls"], 1)
        self.assertEqual(exp["counters"]["rejected_turns"], 0)

    def test_exhausted_retry_stops_this_arm_not_other_arms(self) -> None:
        self.assertEqual(self.generate(reject={1, 2}), "PARTIAL")
        exp = self.load()
        first = self.ep(exp)
        self.assertEqual(first["status"], "rejected")
        self.assertFalse(first["valid"])
        self.assertIsNone(first["match"])
        self.assertIsNone(first["response_text"])
        self.assertEqual(first["raw"], self.read("attempts/002.json")["raw"])
        blocked = self.ep(exp, step=2)
        self.assertEqual((blocked["status"], blocked["missing_reason"]),
                         ("missing", "branch_ended_after_rejection"))
        self.assertEqual(self.ep(exp, arm="A")["call"], 3)
        self.assertEqual(exp["complete_seeds"], [SEEDS[1]])
        self.assertEqual(exp["comparison"]["denominator"], 4)
        self.assertEqual(exp["metrics"][0]["scores"], {arm: None for arm in ARMS})
        self.assertEqual(exp["counters"]["rejected_turns"], 1)
        self.assertEqual(exp["warnings"], [])

    def test_live_snapshot_exposes_durable_attempts_before_turns_flush(self) -> None:
        self.assertEqual(self.generate(stop_after=2), "CLOCK_STOP")
        self.set_progress_state("RUNNING")
        self.write("turns.json", [])
        exp = self.load()
        self.assertEqual(self.ep(exp, step=2)["status"], "valid")
        self.assertEqual(self.ep(exp, step=3)["status"], "pending")
        self.assertEqual(self.ep(exp, arm="B")["status"], "pending")
        self.assertEqual(exp["warnings"], [])
        self.assertEqual(exp["comparison"]["denominator"], 0)

    def test_bad_progress_does_not_discard_verified_reply_or_claim_active_pending(self) -> None:
        self.assertEqual(self.generate(stop_after=1), "CLOCK_STOP")
        (self.path / "progress.json").write_text('{"reserved":1,"reserved":2}', encoding="utf-8")
        exp = self.load()
        self.assertEqual(exp["status"], "UNVERIFIED_PROGRESS")
        self.assertEqual(self.ep(exp)["status"], "valid")
        self.assertEqual(self.ep(exp, step=2)["status"], "uncertain")
        self.assertIn("duplicate key", exp["warnings"][0])

    def test_active_reservation_differs_from_transport_unknown(self) -> None:
        self.assertEqual(self.generate(uncertain=2), "UNCERTAIN_DO_NOT_REPEAT")
        exp = self.load()
        undecided = self.ep(exp, step=2)
        self.assertEqual((undecided["status"], undecided["missing_reason"]), ("uncertain", "TimeoutError"))
        self.assertIsNone(undecided["raw"])
        self.assertIsNone(undecided["match"])
        self.assertEqual(exp["unlogged_calls"], 1)
        self.assertEqual(self.ep(exp, step=3)["status"], "missing")

        item = self.read("attempts/002.json")
        del item["transport_error"]
        self.write("attempts/002.json", item)
        self.set_progress_state("RUNNING")
        exp = self.load()
        self.assertEqual(self.ep(exp, step=2)["status"], "pending")
        self.assertEqual(exp["unlogged_calls"], 1)

    def test_attempt_number_gap_preserves_prefix_and_never_promotes_later_calls(self) -> None:
        self.assertEqual(self.generate(), "COMPLETE")
        (self.path / "attempts/002.json").unlink()
        exp = self.load()
        self.assertEqual(self.ep(exp)["status"], "valid")
        self.assertEqual(self.ep(exp, step=2)["missing_reason"], "missing_reserved_attempt")
        self.assertEqual(self.ep(exp, step=3)["status"], "missing")
        self.assertEqual(exp["status"], "UNVERIFIED_COMPLETE")
        self.assertEqual(exp["reserved"], 48)
        self.assertEqual(exp["complete_triplets"], 0)
        self.assertIsNone(exp["delta_ba"])

    def test_original_validator_requires_real_metadata_and_rejects_replaced_content(self) -> None:
        self.assertEqual(self.generate(stop_after=1), "CLOCK_STOP")
        original = self.read("attempts/001.json")
        for replacement in (
            {"done": False}, {"done_reason": "length"}, {"model": "unexpected"},
            {"raw": '{"line":"x","line":"z","note":"n","action":"ask"}'},
            {"response": {"line": "replaced", "action": "ask", "note": "fake"}},
            {"week": True}, {"arm": "B"}, {"attempt": 2}, {"event_id": 0},
            {"request_sha": "not-a-hash"},
        ):
            with self.subTest(replacement=replacement):
                self.write("attempts/001.json", {**original, **replacement})
                exp = self.load()
                self.assertEqual(self.ep(exp)["status"], "uncertain")
                self.assertIsNone(self.ep(exp)["raw"])
                self.assertIsNone(self.ep(exp)["match"])
                self.assertEqual(exp["valid_calls"], 0)

    def test_cache_artifacts_cannot_invent_replies_or_scores(self) -> None:
        self.assertEqual(self.generate(stop_after=1), "CLOCK_STOP")
        turns = self.read("turns.json")
        turns[0]["match"] = 0
        turns[0]["partner"] = "Подмена"
        turns[0]["response"]["line"] = "Подмена"
        turns.append({**turns[0], "week": 2, "call": 2})
        self.write("turns.json", turns)
        self.write("results.json", [{"seed": SEEDS[0], "valid": True, "scores": {arm: 1.0 for arm in ARMS}}])
        exp = self.load()
        self.assertEqual(self.ep(exp)["match"], 1)
        self.assertNotEqual(self.ep(exp)["response_text"], "Подмена")
        self.assertNotEqual(self.ep(exp)["partner"], "Подмена")
        self.assertFalse(self.ep(exp, step=2)["valid"])
        self.assertEqual(exp["complete_triplets"], 0)
        self.assertTrue(any("turns.json" in warning for warning in exp["warnings"]))
        self.assertTrue(any("results.json" in warning for warning in exp["warnings"]))

    def test_digest_must_match_branch_history_even_when_cache_agrees(self) -> None:
        self.assertEqual(self.generate(), "COMPLETE")
        attempt = self.read("attempts/009.json")
        self.write("attempts/009.json", {**attempt, "request_sha": "0" * 64})
        turns = self.read("turns.json")
        turns[8]["request_sha"] = "0" * 64
        self.write("turns.json", turns)
        exp = self.load()
        self.assertEqual(exp["status"], "UNVERIFIED_COMPLETE")
        self.assertEqual(exp["valid_calls"], 8)
        self.assertEqual(exp["reserved"], 48)
        self.assertEqual(self.ep(exp, arm="A")["status"], "uncertain")
        self.assertIsNone(self.ep(exp, arm="A")["response_text"])
        self.assertTrue(any("reconstructed branch history" in warning for warning in exp["warnings"]))

    def test_self_consistent_response_edit_breaks_the_next_request(self) -> None:
        self.assertEqual(self.generate(stop_after=2), "CLOCK_STOP")
        first = self.read("attempts/001.json")
        first["response"]["line"] = "Изменённая реплика."
        first["raw"] = json.dumps(first["response"], ensure_ascii=False)
        self.write("attempts/001.json", first)
        exp = self.load()
        # A request hash does not authenticate its own response. The next
        # request must nevertheless commit to the actual preceding reply.
        self.assertTrue(self.ep(exp)["valid"])
        self.assertEqual(self.ep(exp, step=2)["status"], "uncertain")
        self.assertEqual(exp["valid_calls"], 1)

    def test_unknown_writer_or_profile_does_not_render_model_replies(self) -> None:
        self.assertEqual(self.generate(stop_after=1), "CLOCK_STOP")
        plan = self.read("plan.json")
        for field in ("code", "profile_sha"):
            with self.subTest(field=field):
                self.write("plan.json", {**plan, field: "0" * 64})
                exp = self.load()
                self.assertEqual(exp["status"], "INVALID_PLAN")
                self.assertEqual(exp["valid_calls"], 0)

    def test_invalid_budget_plan_or_symlink_never_yields_replies(self) -> None:
        self.assertEqual(self.generate(stop_after=1), "CLOCK_STOP")
        plan = self.read("plan.json")
        self.write("plan.json", {**plan, "cap": 96})
        self.assertEqual(self.load()["status"], "INVALID_PLAN")
        self.assertEqual(self.load()["valid_calls"], 0)
        self.write("plan.json", plan)
        attempt = self.path / "attempts/001.json"
        outside = self.path.parent / "outside.json"
        attempt.rename(outside)
        attempt.symlink_to(outside)
        exp = self.load()
        self.assertTrue(any("symbolic link refused" in warning for warning in exp["warnings"]))
        self.assertEqual(self.ep(exp)["status"], "uncertain")
        self.assertEqual(exp["valid_calls"], 0)

    def test_budget_stop_reports_one_complete_seed_and_no_fake_second_seed(self) -> None:
        self.assertEqual(self.generate(prior=72), "PARTIAL_BUDGET")
        exp = self.load()
        self.assertEqual(exp["counters"]["limit"], 24)
        self.assertEqual(exp["counters"]["reserved"], 24)
        self.assertEqual(exp["complete_seeds"], [SEEDS[0]])
        self.assertEqual(self.ep(exp, seed=SEEDS[1])["status"], "missing")
        self.assertIsNone(self.ep(exp, seed=SEEDS[1])["raw"])
        self.assertEqual(exp["warnings"], [])


class CoverageWidgetTests(unittest.TestCase):
    def test_native_cells_and_zero_based_pick_for_both_versions(self) -> None:
        try:
            godot = find_godot()
        except SystemExit as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "check_coverage.gd"
            script.write_text(textwrap.dedent("""\
                extends SceneTree
                const COVERAGE := preload("res://pf4_lab/coverage.gd")
                var clicks := []

                func _initialize() -> void:
                    call_deferred("_verify")

                func _verify() -> void:
                    var widget := COVERAGE.new()
                    root.add_child(widget)
                    widget.picked.connect(func(step: int, arm: String): clicks.append([step, arm]))
                    var eps := [
                        {"seed": 48001, "step": 1, "arm": "C", "valid": true, "match": 0.0},
                        {"seed": 48001, "step": 2, "arm": "C", "status": "rejected", "raw": "<b>сырой</b>"},
                        {"seed": 48001, "step": 2, "arm": "A", "valid": true, "match": 1.0,
                         "attempts": [{"state": "rejected", "raw": "ошибка до успешного повтора"}]},
                        {"seed": 48001, "step": 3, "arm": "C", "status": "pending"},
                        {"seed": 48001, "step": 5, "arm": "C", "status": "uncertain"},
                    ]
                    var exp := {"protocol_version": "local-pilot-v1.1", "seeds": [48001, 48002],
                               "episodes": eps, "counters": {"reserved": 3, "limit": 72}}
                    widget.show_coverage(exp, 48001, 1, "C", "A")
                    var grid: GridContainer
                    for child in widget.get_children():
                        if child is GridContainer:
                            grid = child
                    if grid == null or grid.get_child_count() != 36:
                        quit(2)
                        return
                    for i in range(5):
                        var cell: Button = grid.get_node("CoverageCell_C_%d" % [i + 1])
                        if cell.text != ["✓", "×", "…", "—", "?"][i]:
                            quit(3)
                            return
                    var diagnostic := false
                    var retry_diagnostic := false
                    for child in widget.get_children():
                        if child is Label and "<b>сырой</b>" in child.text:
                            diagnostic = true
                        if child is Label and "ошибка до успешного повтора" in child.text:
                            retry_diagnostic = true
                    if not diagnostic or not retry_diagnostic or grid.get_node("CoverageCell_A_2").text != "✓*":
                        quit(4)
                        return
                    grid.get_node("CoverageCell_C_1").pressed.emit()
                    grid.get_node("CoverageCell_B_8").pressed.emit()
                    exp["episodes"] = [{"seed": 48001, "step": 3, "arm": "A", "missing_reason": "ValueError"}]
                    exp["protocol_version"] = "local-pilot-v1"
                    widget.show_coverage(exp, 48001, 2, "A")
                    var old_cell := widget.find_child("CoverageCell_A_3", true, false) as Button
                    if old_cell == null or old_cell.text != "×":
                        quit(5)
                        return
                    old_cell.pressed.emit()
                    if clicks != [[0, "C"], [7, "B"], [2, "A"]]:
                        quit(6)
                        return
                    print("PF150_COVERAGE_OK")
                    quit()
                """), encoding="utf-8")
            run = subprocess.run(
                [godot, "--headless", "--path", str(ROOT / "PsyForgeWhite"), "--script", str(script)],
                capture_output=True, text=True, timeout=15, check=False,
            )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("PF150_COVERAGE_OK", run.stdout)
        self.assertNotIn("SCRIPT ERROR", run.stderr)


if __name__ == "__main__":
    unittest.main()
