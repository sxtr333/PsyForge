"""tests for tools/pf2_accept.py helpers and offline entrypoint."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACCEPT = ROOT / "tools" / "pf2_accept.py"


def _load_accept():
    import importlib.util

    name = "pf2_accept_harness"
    spec = importlib.util.spec_from_file_location(name, ACCEPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class Pf2AcceptHelpersTests(unittest.TestCase):
    def test_build_spatial_v2_matches_session_frames(self) -> None:
        mod = _load_accept()
        build_spatial_v2 = mod.build_spatial_v2

        session = ROOT / "runs" / "demo42" / "session.json"
        if not session.is_file():
            self.skipTest("runs/demo42/session.json missing")
        doc = build_spatial_v2(session)
        data = json.loads(session.read_text(encoding="utf-8"))
        n = len(data["branches"]["A"])
        self.assertEqual(doc["version"], 2)
        self.assertEqual(len(doc["branches"]["A"]), n)
        self.assertEqual(len(doc["branches"]["B"]), n)
        frame0 = doc["branches"]["A"][0]
        self.assertEqual(frame0["tick"], 1)
        self.assertEqual(frame0["action"]["op"], "noop")
        self.assertTrue(frame0["result"]["accepted"])

    def test_golden_hashes_constants_match_disk(self) -> None:
        mod = _load_accept()
        GOLDEN_SHA256, _sha256 = mod.GOLDEN_SHA256, mod._sha256

        for rel, want in GOLDEN_SHA256.items():
            path = ROOT / rel
            if not path.is_file():
                continue
            self.assertEqual(_sha256(path), want, rel)

    def test_offline_subprocess_does_not_call_unittest_discover(self) -> None:
        if not ACCEPT.is_file():
            self.skipTest("tools/pf2_accept.py missing")
        proc = subprocess.run(
            [sys.executable, str(ACCEPT), "--offline"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=600,
            errors="replace",
        )
        combined = (proc.stdout or "") + (proc.stderr or "")
        self.assertNotIn("unittest discover", combined.lower())
        self.assertIn("PASS", proc.stdout)
        if proc.returncode == 0:
            self.assertIn("PF2 OFFLINE OK", proc.stdout)
        else:
            self.assertNotIn("PF2 OFFLINE OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()