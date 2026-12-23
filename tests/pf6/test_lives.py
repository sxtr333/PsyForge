"""Same outside event, private memory, different act. Not a treatment result."""

import unittest

from psyforge.pf6.lives import build


class TwoLives(unittest.TestCase):
    def test_same_situation_different_act(self) -> None:
        lives = build()
        self.assertTrue(lives["same_event"])
        field, plain = lives["branches"]
        self.assertEqual(field["client"]["perception"], plain["client"]["perception"])
        self.assertEqual(field["client"]["action"], "уточнить")
        self.assertEqual(plain["client"]["action"], "настаивать")
        self.assertNotEqual(field["client"]["consequence"], plain["client"]["consequence"])

    def test_plain_copy_does_not_hear_the_field(self) -> None:
        lives = build()
        field, plain = lives["branches"]
        self.assertIsNotNone(field["heard"])
        self.assertIsNone(plain["heard"])
        self.assertFalse(any("недоверие" in item for item in plain["client"]["memory"]))
        self.assertTrue(any("недоверие" in item for item in field["client"]["memory"]))
