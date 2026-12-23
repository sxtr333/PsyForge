import json
import unittest
from pathlib import Path

from pfkit.contracts import Pair
from psyforge import archive

ROOT = Path(__file__).resolve().parents[2] / "pfkit" / "examples"


class ExportTests(unittest.TestCase):
    def test_matches_fixture_session(self):
        pair = Pair.model_validate_json((ROOT / "pair.json").read_bytes())
        expected = json.loads((ROOT / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(archive.export_session(pair), expected)


if __name__ == "__main__":
    unittest.main()