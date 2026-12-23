import unittest

from psyforge.pf5 import research, world


def observe(actions, **options):
    state = world.initial_state("S01", **options)
    for action in actions:
        state = world.reduce(state, action)
    return state


PREFIX = ["begin", "note_lateness", "offer_figures", "no_figures", "question_a"]
W2 = [*PREFIX, "hold", "keep_placement", "close_meeting", "advance_world"]


class ObservationTests(unittest.TestCase):
    def test_baseline_and_session_dont_create_score(self):
        state = observe(PREFIX)
        chart = research.project(state["events"])
        self.assertEqual(len(chart["definitions"]), 14)
        self.assertTrue(all(not item["N"] for item in chart["points"][-1]["measures"].values()))
        self.assertIsNone(chart["points"][0]["event"])
        self.assertEqual(chart["points"][0]["id"], "T0")

    def test_send_wait_and_abstention_give_different_evidence(self):
        for action, expected in (("contact", (1, 1, 0)), ("wait", (0, 1, 0)), ("abstain", (0, 0, 1))):
            with self.subTest(action=action):
                state = observe([*W2, action])
                chart = research.project(state["events"])
                score = chart["points"][-1]["measures"]["conflict"]
                self.assertEqual((score["n"], score["N"], score["unknown"]), expected)
                self.assertEqual(score["rows"][0]["event"], state["events"][-1]["id"])
                self.assertEqual(score["rows"][0]["origin"], "OBSERVED")

    def test_repeated_reversals_require_same_comparison_context(self):
        def ev(num, action, context):
            return {"id": num, "actor": "client", "action": action, "opportunities": ["agreement_break"],
                    "comparison_key": context, "kind": "decision"}

        chart = research.project([ev(1, "ask", "room"), ev(2, "wait", "outside"), ev(3, "wait", "room")])
        self.assertEqual(chart["points"][2]["reversals"], [])
        self.assertEqual(chart["points"][3]["reversals"], ["agreement_break"])
        self.assertTrue(chart["points"][3]["measures"]["agreement_break"]["mixed"])
        self.assertTrue(chart["points"][3]["measures"]["agreement_break"]["repeats"])

    def test_role_line_cannot_be_a_client_measure(self):
        rows = research.evidence_rows([{"id": 1, "actor": "f1", "action": "ask",
                                        "opportunities": ["agreement_break"], "world_id": "W1"}])
        self.assertEqual(rows, [])

    def test_chapter_report_is_evidence_linked_and_limited(self):
        a = observe([*W2, "contact", "check_delivery"])
        b = observe([*W2, "wait"])
        report = research.chapter_report(a, b)
        self.assertEqual(len(report), 13)
        self.assertIn("Квитанция не подтверждает время", report[8]["text"])
        self.assertIn("клинического эффекта", report[11]["text"])
        ids = {e["id"] for e in a["events"]}
        self.assertLessEqual({ref for row in report for ref in row["refs"]}, ids)

    def test_same_outside_action_lists_absence_checks_without_forcing_gap(self):
        a = observe([*W2, "wait"])
        b = observe([*W2, "wait"])
        notes = research.absence_of_difference_notes(a, b)
        self.assertTrue(any("совпали" in note for note in notes))
        self.assertTrue(any("подгонять" in note for note in notes))
        report = research.chapter_report(a, b)
        self.assertIn("совпали", report[9]["text"])

    def test_local_null_delta_checks_explain_missing_y_without_touching_ledger(self):
        checks = research.local_null_delta_checks(
            {"delta_pp": None, "eligible_pairs": 0, "withdrawn_slots": 16},
            [{"branches": {"A": {"slots": [{"slot": 1, "action": "pause"}]},
                           "B": {"slots": [{"slot": 1, "action": "pause"}]}}}],
        )
        ids = {row["id"] for row in checks}
        self.assertIn("no_eligible_y", ids)
        self.assertIn("chain_stopped", ids)
        self.assertIn("same_guide_action_code", ids)
        self.assertIn("no_forced_gap", ids)
        self.assertEqual(research.local_null_delta_checks({"delta_pp": 0.0, "eligible_pairs": 2}), [])


if __name__ == "__main__":
    unittest.main()


