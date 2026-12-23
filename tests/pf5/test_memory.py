import unittest

from psyforge.pf5 import memory, world
from psyforge.pf5 import branches


class StudyMemoryTests(unittest.TestCase):
    def test_operator_history_keeps_exact_branch_only_quote(self):
        baseline, alternative = branches.demonstration_pair()
        a = memory.build(baseline)
        b = memory.build(alternative)
        categories = {key["id"]: key["entries"] for key in a["categories"]}
        self.assertEqual(len(categories), 8)
        self.assertEqual([row["text"] for row in categories["learned_experience"]], [baseline["memory"]["line"]])
        self.assertTrue(categories["decision_consequences"])
        self.assertFalse(next(row["entries"] for row in b["categories"] if row["id"] == "decision_consequences"))

    def test_declined_memory_does_not_make_an_activated_memory(self):
        a, _ = branches.demonstration_pair(return_ok=False)
        categories = memory.build(a)["categories"]
        self.assertFalse(next(row["entries"] for row in categories if row["id"] == "learned_experience"))

    def test_campaign_history_remains_linked_to_previous_branch(self):
        a, _ = branches.demonstration_pair()
        b = world.initial_state("S02")
        categories = memory.build(b, [a])["categories"]
        rows = [item for category in categories for item in category["entries"]]
        self.assertIn(a["branch_id"], {row["branch"] for row in rows})
        self.assertIn(b["branch_id"], {row["branch"] for row in rows})
        keys = {(run["branch_id"], event["id"]) for run in (a, b) for event in run["events"]}
        self.assertLessEqual({(row["branch"], row["event"]) for row in rows}, keys)

    def test_no_private_content_or_engine_inferences(self):
        state = world.initial_state("S05")
        for action in ("begin", "opening", "offer_figures", "no_figures", "question_a"):
            state = world.reduce(state, action)
        state = world.reduce(state, "write_letter", {"text": "НЕ ДЛЯ ПУБЛИЧНОГО ЖУРНАЛА"})
        state = world.reduce(state, "seal_letter")
        ledger = memory.build(state)
        self.assertNotIn("НЕ ДЛЯ ПУБЛИЧНОГО ЖУРНАЛА", str(ledger))
        self.assertTrue(next(row["entries"] for row in ledger["categories"] if row["id"] == "decision_consequences"))


if __name__ == "__main__":
    unittest.main()
