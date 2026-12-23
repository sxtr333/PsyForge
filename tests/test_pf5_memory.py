import unittest

from psyforge.pf5 import branches, memory, world


class Pf5MemoryCategoryTests(unittest.TestCase):
    def test_category_ids_and_legacy_map(self):
        self.assertEqual([key for key, _ in memory.CATEGORIES], [
            "biographical", "episodic", "relationships", "learned_experience", "stated_beliefs",
            "open_contradictions", "promises", "decision_consequences",
        ])
        ledger = memory.build(world.initial_state("S01"))
        self.assertIn("legacy_category_ids", ledger)

    def test_revision_chain_keeps_prior_belief(self):
        state = {
            "chapter": "S01", "branch_id": "unit",
            "events": [
                {"id": "E0001-000000000000000000000001", "action": "ask", "type": "decision",
                 "actor_id": "client", "world_id": "W1", "line": "Спросить", "source": "test", "cause_refs": []},
                {"id": "E0002-000000000000000000000002", "action": "hold", "type": "decision",
                 "actor_id": "client", "world_id": "W1", "line": "Подождать", "source": "test", "cause_refs": []},
            ],
        }
        beliefs = next(c["entries"] for c in memory.build(state)["categories"] if c["id"] == "stated_beliefs")
        self.assertEqual(len(beliefs), 2)
        self.assertTrue(beliefs[0]["revisions"])
        self.assertEqual(beliefs[1]["previous"], beliefs[0]["id"])

    def test_word_action_contradiction_on_ask_then_wait(self):
        _, wait_branch = branches.demonstration_pair()
        contradictions = next(
            c["entries"] for c in memory.build(wait_branch)["categories"] if c["id"] == "open_contradictions"
        )
        self.assertTrue(contradictions)
        self.assertIn("вне", contradictions[0]["text"].lower())


class Pf5MemoryIntegrationTests(unittest.TestCase):
    def test_campaign_pair_matches_pf5_memory_suite(self):
        baseline, alternative = branches.demonstration_pair()
        categories = {key["id"]: key["entries"] for key in memory.build(baseline)["categories"]}
        self.assertTrue(categories["learned_experience"])
        self.assertTrue(categories["decision_consequences"])
        self.assertFalse(next(row["entries"] for row in memory.build(alternative)["categories"]
                              if row["id"] == "decision_consequences"))


if __name__ == "__main__":
    unittest.main()