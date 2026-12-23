"""Раздел 8 ТЗ: детерминизм mock и отсутствие HTTP при mock/replay."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from psyforge import archive, roles
from psyforge.app import run_to_directory
from psyforge.config import build_config


class AcceptanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_mock_same_seed_identical_artifacts(self):
        config = build_config("mock")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = root / "a"
            b = root / "b"
            await run_to_directory(config, 42, a, probe_local=False)
            await run_to_directory(config, 42, b, probe_local=False)
            for name in ("case.json", "events.jsonl", "session.json"):
                self.assertEqual(
                    (a / name).read_bytes(),
                    (b / name).read_bytes(),
                    name,
                )

    async def test_mock_run_issues_no_http(self):
        config = build_config("mock")
        post = AsyncMock()
        with patch("httpx.AsyncClient.post", post):
            with tempfile.TemporaryDirectory() as tmp:
                await run_to_directory(config, 7, Path(tmp) / "run", probe_local=False)
        post.assert_not_called()

    async def test_replay_load_no_http(self):
        config = build_config("mock")
        post = AsyncMock()
        with patch("httpx.AsyncClient.post", post):
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "run"
                await run_to_directory(config, 42, out, probe_local=False)
                pair = archive.load(out)
        self.assertEqual(len(pair.a), 10)
        post.assert_not_called()

    async def test_sixteen_mock_calls_in_meta(self):
        config = build_config("mock")
        with patch("psyforge.app.roles.mock", wraps=roles.mock) as mock_fn:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "run"
                await run_to_directory(config, 42, out, probe_local=False)
                meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
                calls = meta["calls"]
                self.assertEqual(len(calls), 16)
                self.assertTrue(all(c["attempts"] == 0 and c["source"] == "mock" for c in calls))
            self.assertEqual(mock_fn.call_count, 16)


if __name__ == "__main__":
    unittest.main()