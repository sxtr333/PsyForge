"""Figures update from what they can see, not from a stored path."""

import unittest

from psyforge.pf6.field import perceive, scene, visible_places


class FieldCycle(unittest.TestCase):
    def test_vision_stops_when_distrust_appears(self) -> None:
        events = scene()["events"]
        vision = [event for event in events if event.get("role") == "Видение"]
        self.assertTrue(vision)
        last = vision[-1]
        self.assertEqual(last["state"]["Видение"]["feel"], "недоверие")
        self.assertEqual(last["feel"], "недоверие")
        self.assertIn("Стою", last["line"])
        self.assertIn("Конфликт", last["line"])
        place = last["figures"]["Видение"]
        request = last["figures"]["Изначальный запрос"]
        gap = ((place["x"] - request["x"]) ** 2 + (place["z"] - request["z"]) ** 2) ** 0.5
        self.assertGreater(gap, 0.7)

    def test_recovery_does_not_take_the_request_place(self) -> None:
        events = scene()["events"]
        last = events[-1]["figures"]
        request = last["Изначальный запрос"]
        recovery = last["Выздоровление"]
        gap = ((recovery["x"] - request["x"]) ** 2 + (recovery["z"] - request["z"]) ** 2) ** 0.5
        self.assertGreater(gap, 1.0)
        self.assertEqual(request["x"], -0.15)
        self.assertEqual(request["z"], 1.15)

    def test_perception_has_no_foreign_feeling(self) -> None:
        figures = {"А": {"x": 0.0, "z": 0.0, "feel": "стыд"}, "Б": {"x": 1.0, "z": 0.0, "feel": "гнев"}}
        seen = visible_places(figures)
        self.assertEqual(set(seen[0]), {"name", "x", "z"})
        sight = perceive("А", (0.0, 0.0), seen)
        self.assertEqual(set(sight), {"who", "distance", "x", "z"})
        self.assertNotIn("feel", sight)
