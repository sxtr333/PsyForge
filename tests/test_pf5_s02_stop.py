import unittest

from psyforge.pf5 import world


class S02StopTests(unittest.TestCase):
    def test_stop_blocks_exercise_until_resume(self):
        state = world.initial_state("S02")
        state = world.reduce(state, "begin")
        state = world.reduce(state, "stop")
        ids = {row["id"] for row in world.available_actions(state)}
        self.assertEqual(state["phase"], "stopped")
        self.assertIn("resume_exercise", ids)
        self.assertNotIn("opening", ids)
        self.assertNotIn("offer_figures", ids)
        # New role/exercise moves stay unavailable until resume.
        forbidden = {row["id"] for row in world.available_actions(state)
                     if row["id"] not in {"resume_exercise", "finish", "advance_world", "pause"}}
        self.assertFalse(forbidden, forbidden)
        state = world.reduce(state, "resume_exercise")
        self.assertNotEqual(state["phase"], "stopped")
        self.assertTrue(any(row["id"] == "opening" or "offer" in row["id"]
                            for row in world.available_actions(state))
                        or state["phase"] in {"entry", "contract", "figure_consent"})


if __name__ == "__main__":
    unittest.main()
