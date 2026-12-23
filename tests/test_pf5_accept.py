"""Unit tests for tools/pf5_accept helpers (no Ollama)."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import pf5_accept as accept


class AcceptHelperTests(unittest.TestCase):
    def test_g1_document_gate_passes_on_stock_catalog(self):
        report = accept.check_g1_document()
        self.assertEqual(report.status, "PASS")
        self.assertTrue(all(row.ok for row in report.checks))

    def test_g3_world_fork_receipt_rules(self):
        report = accept.check_g3_causal_world()
        self.assertEqual(report.status, "PASS")
        self.assertTrue(report.evidence["explain_status"] == "linked")

    def test_attempt_digest_audit_on_saved_journal(self):
        out = accept.DEFAULT_LOCAL_OUT
        if not (out / "attempts").is_dir():
            self.skipTest("production local-s01 journal absent")
        rows = accept._attempt_digest_audit(out)
        self.assertTrue(rows)
        self.assertTrue(all(row["reservation_digest_ok"] and row["result_digest_ok"] for row in rows))

    def test_write_reports_stays_under_pf5_out(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            with self.assertRaises(ValueError):
                accept.write_reports({"gates": []}, target)
        with tempfile.TemporaryDirectory() as folder:
            nested = accept.OUT / "accept" / "pytest-tmp"
            nested.mkdir(parents=True, exist_ok=True)
            payload = accept.run_acceptance(require_local=False)
            path = accept.write_reports(payload, nested)
            self.assertTrue(path.is_file())
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("summary", loaded)
            shutil.rmtree(nested)

    def test_run_acceptance_offline_without_require_local(self):
        payload = accept.run_acceptance(require_local=False)
        self.assertIn(payload["summary"]["gates"]["G2"]["status"], ("PARTIAL", "PASS"))
        self.assertTrue(payload["summary"]["gates"]["G1"]["status"] == "PASS")

    def test_require_local_uses_evidence_verify_only(self):
        with patch.object(accept.e, "verify", wraps=accept.e.verify) as verify:
            accept.run_acceptance(require_local=True)
        verify.assert_called()
        self.assertFalse(any("network during verify" in str(c) for c in verify.call_args_list))


if __name__ == "__main__":
    unittest.main()