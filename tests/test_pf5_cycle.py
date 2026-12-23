import unittest

from psyforge.pf5 import cycle, world


PREFIX = ["begin", "note_lateness", "offer_figures", "no_figures", "question_a"]
W2 = [*PREFIX, "hold", "keep_placement", "close_meeting", "advance_world"]


class CycleTests(unittest.TestCase):
    def test_markers_follow_therapy_life_order_without_inventing_stages(self):
        state = world.initial_state("S01", channel=True)
        for action in [*W2, "contact", "check_delivery"]:
            state = world.reduce(state, action)
        view = cycle.project(state["events"])
        self.assertIn("meeting", {row["stage"] for row in view["markers"]})
        self.assertIn("decision", {row["stage"] for row in view["markers"]})
        self.assertIn("consequence", {row["stage"] for row in view["markers"]})
        self.assertTrue(any(row.get("simulator_rule") for row in view["markers"] if row["stage"] == "consequence"))
        self.assertIn("Порядок маркеров", view["note"])

    def test_ask_then_wait_is_divergent_not_causal_claim(self):
        state = world.initial_state("S01", channel=True)
        for action in [*PREFIX, "ask", "acknowledge_lateness", "keep_placement",
                       "close_meeting", "advance_world", "wait"]:
            state = world.reduce(state, action)
        gaps = cycle.word_action_gaps(state["events"])
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["kind"], "divergent")
        self.assertEqual(gaps[0]["cabinet_action"], "ask")
        self.assertEqual(gaps[0]["outside_action"], "wait")
        self.assertIn("не доказанный откат", gaps[0]["text"])

    def test_missing_stages_listed_when_meeting_only(self):
        state = world.initial_state("S01")
        state = world.reduce(state, "begin")
        missing = cycle.gaps(state["events"])
        self.assertTrue(any("повседневной" in title or "Самостоятельное" in title for title in missing))


if __name__ == "__main__":
    unittest.main()
