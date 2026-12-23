import unittest

from psyforge.pf5 import branches, hypotheses, research, world


PREFIX = ["begin", "note_lateness", "offer_figures", "no_figures", "question_a", "hold",
          "keep_placement", "close_meeting", "advance_world"]


class Pf5HypothesisTests(unittest.TestCase):
    def test_simulator_rule_explains_receipt_after_contact(self):
        state = world.initial_state("S01")
        for action in [*PREFIX, "contact", "check_delivery"]:
            state = world.reduce(state, action)
        close = next(e for e in state["events"] if e["action"] == "close_meeting")
        result = hypotheses.check_hypothesis(state, anchor_event_id=close["id"],
                                             watched_action="contact", watched_phase="W2")
        rule = result["checks"]["explained_by_simulator_rule"]
        self.assertTrue(rule["value"])
        self.assertIn("симулятор", rule["note"].lower())

    def test_no_causation_caveat_on_sequence(self):
        left, right = branches.demonstration_pair()
        close = next(e for e in left["events"] if e["action"] == "close_meeting")
        result = hypotheses.check_hypothesis(left, anchor_event_id=close["id"],
                                             watched_action="contact", watched_phase="W2",
                                             control_branch=right)
        self.assertIn("не доказывает", result["caveat"].lower())

    def test_project_and_report_expose_cycle(self):
        state = world.initial_state("S01")
        for action in [*PREFIX, "contact", "check_delivery", "advance_world",
                       "enter_return", "permit_memory", "recall", "end_return"]:
            state = world.reduce(state, action)
        chart = research.project(state["events"])
        self.assertIn("meeting", chart["cycle"]["summary"])
        self.assertIn("outside_decision", chart["cycle"]["summary"])
        report = research.chapter_report(state)
        self.assertEqual(len(report), 13)
        self.assertIn("Цикл встреча–жизнь", report[-1]["title"])


if __name__ == "__main__":
    unittest.main()