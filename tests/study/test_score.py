import unittest
from pathlib import Path

from pfkit.contracts import Pair
from psyforge import study

ROOT = Path(__file__).resolve().parents[2] / "pfkit" / "examples"


class StudyTests(unittest.TestCase):
    def test_fixture_pair_delta(self):
        pair = Pair.model_validate_json((ROOT / "pair.json").read_bytes())
        self.assertEqual(study.score(pair.case, pair.a), False)
        self.assertEqual(study.score(pair.case, pair.b), True)
        summary = study.summarize((pair,))
        self.assertEqual(summary["n_valid"], 1)
        self.assertEqual(summary["delta_pp"], 100.0)


if __name__ == "__main__":
    unittest.main()