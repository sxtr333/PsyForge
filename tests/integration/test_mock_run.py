import json
import tempfile
import unittest
from pathlib import Path

from psyforge import archive, study
from psyforge.app import run_to_directory
from psyforge.config import build_config


class MockRunTests(unittest.IsolatedAsyncioTestCase):
    async def test_mock_run_roundtrip(self):
        config = build_config("mock")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "demo"
            pair = await run_to_directory(config, 42, out, probe_local=False)
            loaded = archive.load(out)
            self.assertEqual(loaded.case.case_id, pair.case.case_id)
            self.assertEqual(len(loaded.a), 10)
            session = json.loads((out / "session.json").read_text(encoding="utf-8"))
            self.assertEqual(len(session["branches"]["A"]), 10)
            study.summarize((loaded,))


if __name__ == "__main__":
    unittest.main()