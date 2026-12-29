import unittest

from psyforge.studio import model
from tools import studio_horizon as h


class Horizon(unittest.TestCase):
    def test_isolation_and_reproduction(self):
        default = model.trajectory(42, 1)
        a = h.run("dispatcher", 91601, False)
        b = h.run("organizer", 91601, False)
        self.assertNotEqual(a["request"], b["request"])
        self.assertEqual(a["request"], a["branches"][0]["episodes"][60]["frames"][0]["line"])
        self.assertEqual(default, model.trajectory(42, 1))
        result = h.audit(a, a)
        self.assertEqual(result, h.audit(h.run("dispatcher", 91601, False), a))
        self.assertTrue(all(x["different"] == 0 for x in result["results"].values()))

    def test_detect_corruption(self):
        a = h.run("restorer", 91602, True)
        off = h.run("restorer", 91602, False)
        h.audit(a, off)
        episodes = a["branches"][1]["episodes"]
        for i, field, message in [(0, "date", "calendar"), (60, "frames", "meeting"),
                                  (90, "prior", "prior"), (180, "before", "state")]:
            with self.subTest(field=field):
                old = episodes[i][field]
                episodes[i][field] = None
                with self.assertRaisesRegex(ValueError, message):
                    h.audit(a, off)
                episodes[i][field] = old
