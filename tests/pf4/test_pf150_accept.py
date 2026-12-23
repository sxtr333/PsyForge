"""Fail-closed checks for REF acceptance (native mutation is opt-in)."""
from __future__ import annotations

import argparse
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import pf150_accept as accept


class RefAcceptanceTests(unittest.TestCase):
    def test_exact_pose_bounds_and_wraparound(self):
        self.assertTrue(accept.pose_matches([0.02, 0, 180], [0, 0, -179]))
        for invalid in ([0.02001, 0, 180], [0.02, 0.02, 180], [0, 0, 179.999],
                        [float("nan"), 0, 180], [0, 0, True]):
            with self.subTest(pose=invalid):
                self.assertFalse(accept.pose_matches(invalid, [0, 0, -179]))

    def test_only_the_service_prefix_is_removed(self):
        self.assertTrue(accept.line_matches("Неделя 13   /   " + accept.PLAN, accept.PLAN, 13))
        self.assertTrue(accept.line_matches(accept.PLAN, accept.PLAN, 13))
        for invalid in ("Неделя 14 / " + accept.PLAN, accept.PLAN + " ", accept.PLAN.lower(), None):
            with self.subTest(line=invalid):
                self.assertFalse(accept.line_matches(invalid, accept.PLAN, 13))

    def test_primary_route_and_every_checkpoint_required_once(self):
        route = "PF150_ROUTE " + json.dumps({"script": accept.MAIN, "driver": "X11"})
        step = 'PF150_STEP {"id": "click", "observed": {}}'
        good = "\n".join([route, step, "PF150_DONE"])
        self.assertEqual(accept.parse_trace(good, 0, {"click": {}}), ({"click": {}}, []))
        for broken in (good.replace("lab_main.gd", "other.gd"), good.replace("X11", "headless"),
                       good + "\nERROR: unrelated engine failure", good + "\n" + step,
                       good.replace(step + "\n", ""), good.replace("PF150_DONE", "")):
            with self.subTest(stdout=broken):
                self.assertTrue(accept.parse_trace(broken, 0, {"click": {}})[1])
        self.assertTrue(accept.parse_trace(good, 1, {"click": {}})[1])

    def test_evidence_writer_does_not_follow_links(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            original = root / "original"
            original.write_bytes(b"untouched")
            for name in ("symbolic", "hard"):
                destination = root / name
                if name == "symbolic":
                    destination.symlink_to(original)
                else:
                    destination.hardlink_to(original)
                accept.write_evidence(destination, b"new evidence")
                self.assertFalse(destination.is_symlink())
                self.assertEqual(destination.read_bytes(), b"new evidence")
                self.assertEqual(original.read_bytes(), b"untouched")

    @unittest.skipUnless(os.environ.get("PF150_NATIVE_NEGATIVE") == "1", "opt-in native mutation")
    def test_disconnected_graph_cannot_report_success(self):
        original = accept.make_probe_project
        hook = "\tplot.picked.connect(func(i: int): _seek_frame(i * 2))"

        def disconnected(temp: Path) -> Path:
            project = original(temp)
            main = project / accept.MAIN.removeprefix("res://")
            script = main.read_text(encoding="utf-8")
            self.assertEqual(script.count(hook), 1)
            main.write_text(script.replace(hook, "\t# Negative control: disconnected graph."), encoding="utf-8")
            return project

        log = io.StringIO()
        with tempfile.TemporaryDirectory(prefix="pf150-negative-") as work:
            with patch.object(accept, "make_probe_project", disconnected):
                with redirect_stdout(log), redirect_stderr(log):
                    success = accept.launch(accept.ARCHIVE, Path(work), argparse.Namespace(
                        out=None, resolution=["1152x720"], timeout=45))
        self.assertFalse(success, log.getvalue())
        self.assertIn("PF150_DONE", log.getvalue(), "negative run did not reach actual GUI checkpoints")
        self.assertRegex(log.getvalue(), r"primary-week13-a: .*week mismatch")


if __name__ == "__main__":
    unittest.main()
