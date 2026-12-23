"""spatial.json v2 atomic I/O, session_sha256, and integrity checks."""
from __future__ import annotations

import json
import os
import unittest
import unittest.mock
from pathlib import Path
from tempfile import TemporaryDirectory

from pfkit.contracts import NAMES, ORDER

from psyforge.spatial_io import (
    SpatialAction,
    SpatialBranches,
    SpatialDocument,
    SpatialIOError,
    SpatialObject,
    SpatialResult,
    SpatialSnapshot,
    dump_document,
    hash_session_file,
    iter_runs_with_spatial,
    load_document,
    parse_document,
    save_document,
)

ROOT = Path(__file__).resolve().parents[2]
DEMO42 = ROOT / "runs" / "demo42"


def _noop_snap(tick: int) -> SpatialSnapshot:
    from pfkit.contracts import Actor

    actor: Actor = ORDER[tick]
    return SpatialSnapshot(
        tick=tick,
        actor=actor,
        objects=(),
        action=SpatialAction(op="noop", object_id=None, target=None),
        result=SpatialResult(accepted=True, code=None),
        path=(),
    )


def _document_for_session(session_path: Path, *, run_id: str = "test-run") -> SpatialDocument:
    session = json.loads(session_path.read_text(encoding="utf-8"))
    digest = hash_session_file(session_path)
    n_a = len(session["branches"]["A"])
    n_b = len(session["branches"]["B"])
    return SpatialDocument(
        version=2,
        scenario_id="shared-table",
        run_id=run_id,
        session_sha256=digest,
        units="m",
        branches=SpatialBranches(
            A=tuple(_noop_snap(i) for i in range(n_a)),
            B=tuple(_noop_snap(i) for i in range(n_b)),
        ),
    )


class SpatialIOTests(unittest.TestCase):
    def test_hash_and_round_trip_demo42(self):
        session_path = DEMO42 / "session.json"
        self.assertTrue(session_path.is_file(), "runs/demo42 required for regression")
        doc = _document_for_session(session_path)
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run-one"
            run_dir.mkdir()
            session_copy = run_dir / "session.json"
            session_copy.write_bytes(session_path.read_bytes())
            spatial_path = run_dir / "spatial.json"
            save_document(spatial_path, doc, session_path=session_copy)
            restored = load_document(spatial_path, session_path=session_copy)
            self.assertEqual(restored, doc)
            self.assertEqual(parse_document(dump_document(doc)), doc)

    def test_session_sha256_mismatch_on_load(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "pair-a"
            run_dir.mkdir()
            session_copy = run_dir / "session.json"
            session_copy.write_bytes(session_path.read_bytes())
            spatial_path = run_dir / "spatial.json"
            save_document(spatial_path, doc, session_path=session_copy)
            session_copy.write_text(session_copy.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with self.assertRaises(SpatialIOError):
                load_document(spatial_path, session_path=session_copy)

    def test_save_rejects_wrong_digest(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        doc = doc.model_copy(update={"session_sha256": "0" * 64})
        with TemporaryDirectory() as tmp:
            spatial_path = Path(tmp) / "spatial.json"
            with self.assertRaises(SpatialIOError):
                save_document(spatial_path, doc, session_path=session_path)

    def test_frame_count_mismatch(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        doc = doc.model_copy(
            update={
                "branches": SpatialBranches(
                    A=doc.branches.A[:-1],
                    B=doc.branches.B,
                )
            }
        )
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run-b"
            run_dir.mkdir()
            session_copy = run_dir / "session.json"
            session_copy.write_bytes(session_path.read_bytes())
            spatial_path = run_dir / "spatial.json"
            save_document(spatial_path, doc, session_path=session_copy)
            with self.assertRaises(SpatialIOError):
                load_document(spatial_path, session_path=session_copy)

    def test_skip_tick_sequence(self):
        session_path = DEMO42 / "session.json"
        snaps = list(_document_for_session(session_path).branches.A)
        bad = snaps[1].model_copy(update={"tick": 3})
        doc = _document_for_session(session_path)
        doc = doc.model_copy(
            update={"branches": SpatialBranches(A=tuple([snaps[0], bad, *snaps[2:]]), B=doc.branches.B)}
        )
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run-c"
            run_dir.mkdir()
            session_copy = run_dir / "session.json"
            session_copy.write_bytes(session_path.read_bytes())
            spatial_path = run_dir / "spatial.json"
            save_document(spatial_path, doc, session_path=session_copy)
            with self.assertRaises(SpatialIOError):
                load_document(spatial_path, session_path=session_copy)

    def test_actor_mismatch(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        snap0 = doc.branches.A[0].model_copy(update={"actor": "mother"})
        doc = doc.model_copy(
            update={"branches": SpatialBranches(A=(snap0, *doc.branches.A[1:]), B=doc.branches.B)}
        )
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run-d"
            run_dir.mkdir()
            session_copy = run_dir / "session.json"
            session_copy.write_bytes(session_path.read_bytes())
            spatial_path = run_dir / "spatial.json"
            save_document(spatial_path, doc, session_path=session_copy)
            with self.assertRaises(SpatialIOError):
                load_document(spatial_path, session_path=session_copy)

    def test_double_hold_same_tick(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        objects = (
            SpatialObject(
                id="cube",
                kind="cube",
                xyz=[0.0, 0.05, 0.0],
                yaw_deg=0.0,
                held_by="self",
            ),
            SpatialObject(
                id="cylinder",
                kind="cylinder",
                xyz=[0.5, 0.05, 0.0],
                yaw_deg=0.0,
                held_by="self",
            ),
        )
        snap = doc.branches.A[2].model_copy(update={"objects": objects})
        doc = doc.model_copy(
            update={"branches": SpatialBranches(A=doc.branches.A[:2] + (snap,) + doc.branches.A[3:], B=doc.branches.B)}
        )
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run-e"
            run_dir.mkdir()
            session_copy = run_dir / "session.json"
            session_copy.write_bytes(session_path.read_bytes())
            spatial_path = run_dir / "spatial.json"
            save_document(spatial_path, doc, session_path=session_copy)
            with self.assertRaises(SpatialIOError):
                load_document(spatial_path, session_path=session_copy)

    def test_atomic_write_no_temp_leftovers(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        with TemporaryDirectory() as tmp:
            parent = Path(tmp)
            spatial_path = parent / "spatial.json"
            save_document(spatial_path, doc, session_path=session_path)
            leftovers = [p.name for p in parent.iterdir() if p.name.startswith(".spatial_tmp_")]
            self.assertEqual(leftovers, [])

    def test_path_with_spaces(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run with spaces"
            run_dir.mkdir()
            session_copy = run_dir / "session.json"
            session_copy.write_bytes(session_path.read_bytes())
            spatial_path = run_dir / "spatial.json"
            save_document(spatial_path, doc, session_path=session_copy)
            load_document(spatial_path, session_path=session_copy)

    def test_v1_session_without_spatial_file(self):
        """v1 runs expose session.json only; spatial is optional until objects scenario."""
        session_path = DEMO42 / "session.json"
        self.assertTrue(session_path.is_file())
        digest = hash_session_file(session_path)
        self.assertEqual(len(digest), 64)
        with TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "v1-only"
            run_dir.mkdir()
            copy = run_dir / "session.json"
            copy.write_bytes(session_path.read_bytes())
            self.assertFalse((run_dir / "spatial.json").is_file())
            listed = list(iter_runs_with_spatial(run_dir.parent))
            self.assertEqual(listed, [])

    def test_rejected_export_must_be_noop(self):
        with self.assertRaises(ValueError):
            SpatialSnapshot(
                tick=2,
                actor=ORDER[2],
                objects=(),
                action=SpatialAction(op="take", object_id="cube", target=None),
                result=SpatialResult(accepted=False, code="blocked"),
                path=(),
            )

    def test_atomic_write_cleans_on_failure(self):
        session_path = DEMO42 / "session.json"
        doc = _document_for_session(session_path)
        with TemporaryDirectory() as tmp:
            parent = Path(tmp)
            spatial_path = parent / "spatial.json"
            real_replace = os.replace

            def fail_replace(src, dst):
                if str(dst) == str(spatial_path):
                    raise OSError("simulated failure")
                return real_replace(src, dst)

            with unittest.mock.patch("psyforge.spatial_io.io.os.replace", side_effect=fail_replace):
                with self.assertRaises(OSError):
                    save_document(spatial_path, doc, session_path=session_path)
            self.assertFalse(spatial_path.exists())
            leftovers = [p.name for p in parent.iterdir() if p.name.startswith(".spatial_tmp_")]
            self.assertEqual(leftovers, [])

    def test_iter_runs_with_spatial(self):
        session_path = DEMO42 / "session.json"
        if not session_path.is_file():
            self.skipTest("demo42 missing")
        doc = _document_for_session(session_path, run_id="listed")
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "runs root"
            root.mkdir()
            plain = root / "plain"
            plain.mkdir()
            (plain / "session.json").write_bytes(session_path.read_bytes())
            spatial_run = root / "with-spatial"
            spatial_run.mkdir()
            (spatial_run / "session.json").write_bytes(session_path.read_bytes())
            save_document(spatial_run / "spatial.json", doc, session_path=spatial_run / "session.json")
            found = list(iter_runs_with_spatial(root))
            self.assertEqual(found, [spatial_run])

    def test_session_speakers_align_with_order(self):
        session = json.loads((DEMO42 / "session.json").read_text(encoding="utf-8"))
        for label in ("A", "B"):
            for tick, frame in enumerate(session["branches"][label]):
                self.assertEqual(frame["speaker"], NAMES[ORDER[tick]])


if __name__ == "__main__":
    unittest.main()