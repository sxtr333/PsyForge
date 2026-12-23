"""Archive save/load, export_session, and integrity checks."""
from __future__ import annotations

import json
import os
import unittest
import unittest.mock
from pathlib import Path

from pfkit.contracts import ORDER, Pair

from psyforge.archive import ArchiveError, export_session, load, save
from psyforge.spatial_io import (
    SpatialAction,
    SpatialBranches,
    SpatialDocument,
    SpatialResult,
    SpatialSnapshot,
    hash_session_bytes,
)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "pfkit" / "examples"

_ROUTE = {"backend": "mock", "model": "mock-local", "timeout_s": 60.0, "max_tokens": 256}

# Coherent metadata sample for the coordinator / integration tests.
INTEGRATOR_METADATA_TEMPLATE = {
    "run_id": "fixture-quiet-run",
    "scenario_version": "quiet-v1",
    "code_version": "unknown",
    "routes": {
        "mother": _ROUTE,
        "self": _ROUTE,
        "brother": _ROUTE,
    },
    "prompt_hashes": {
        "mother": "0" * 64,
        "self": "1" * 64,
        "brother": "2" * 64,
    },
    "summary": {
        "n_total": 1,
        "n_valid": 1,
        "n_excluded": 0,
        "missing_a": 0,
        "missing_b": 0,
        "rate_a": 0.0,
        "rate_b": 1.0,
        "delta_pp": 100.0,
        "wins_a": 0,
        "wins_b": 1,
        "ties": 0,
        "cases": [{
            "case_id": "fixture-quiet",
            "a": False,
            "b": True,
            "delta": 1,
        }],
    },
    "spatial": None,
}


def _fixture_pair() -> Pair:
    return Pair.model_validate_json((EXAMPLES / "pair.json").read_bytes())


def _calls_for_pair(pair: Pair) -> list[dict]:
    out: list[dict] = []
    for branch, stream in (("A", pair.a), ("B", pair.b)):
        for rec in stream:
            if rec.public.tick < 2:
                continue
            out.append({
                "branch": branch,
                "tick": rec.public.tick,
                "source": rec.source,
                "attempts": 0 if rec.source == "mock" else 1,
                "elapsed_ms": 0,
                "input_tokens": None,
                "output_tokens": None,
                "error": None,
            })
    return out


def _metadata_for(pair: Pair) -> dict:
    meta = dict(INTEGRATOR_METADATA_TEMPLATE)
    meta = {**meta, "calls": _calls_for_pair(pair)}
    meta["summary"] = dict(meta["summary"])
    meta["summary"]["cases"] = [dict(meta["summary"]["cases"][0])]
    meta["summary"]["cases"][0]["case_id"] = pair.case.case_id
    return meta


class ArchiveTests(unittest.TestCase):
    def test_export_session_matches_example(self):
        pair = _fixture_pair()
        expected = json.loads((EXAMPLES / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(export_session(pair), expected)
        session_text = json.dumps(export_session(pair), ensure_ascii=False)
        self.assertNotIn("mother_busy", session_text)
        self.assertNotIn("brother_busy", session_text)
        self.assertNotIn('"source"', session_text)

    def test_round_trip(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "run-a"
            save(target, pair, metadata)
            for name in ("case.json", "events.jsonl", "session.json", "meta.json", "summary.json"):
                self.assertTrue((target / name).is_file(), name)
            restored = load(target)
            self.assertEqual(restored, pair)

    def test_round_trip_with_spatial(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        session = export_session(pair)
        session_bytes = json.dumps(session, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        digest = hash_session_bytes(session_bytes)

        def noop(tick: int) -> SpatialSnapshot:
            actor = ORDER[tick]
            return SpatialSnapshot(
                tick=tick,
                actor=actor,
                objects=(),
                action=SpatialAction(op="noop", object_id=None, target=None),
                result=SpatialResult(accepted=True, code=None),
                path=(),
            )

        spatial = SpatialDocument(
            version=2,
            scenario_id="shared-table",
            run_id=metadata["run_id"],
            session_sha256=digest,
            units="m",
            branches=SpatialBranches(
                A=tuple(noop(i) for i in range(len(pair.a))),
                B=tuple(noop(i) for i in range(len(pair.b))),
            ),
        )
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "run-spatial"
            save(target, pair, metadata, spatial=spatial)
            self.assertTrue((target / "spatial.json").is_file())
            meta = json.loads((target / "meta.json").read_text(encoding="utf-8"))
            self.assertIn("spatial.json", meta["sha256"])
            restored = load(target)
            self.assertEqual(restored, pair)

    def test_second_save_rejected(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "run-b"
            save(target, pair, metadata)
            with self.assertRaises(FileExistsError):
                save(target, pair, metadata)

    def test_corrupted_events_line(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "run-c"
            save(target, pair, metadata)
            events_path = target / "events.jsonl"
            lines = events_path.read_text(encoding="utf-8").splitlines()
            lines[3] = "{not-json"
            events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            meta_path = target / "meta.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            from psyforge.archive import _sha256  # noqa: PLC2701

            meta["sha256"]["events.jsonl"] = _sha256(events_path.read_bytes())
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(ArchiveError):
                load(target)

    def test_swapped_branch_in_events(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "run-d"
            save(target, pair, metadata)
            events_path = target / "events.jsonl"
            lines = events_path.read_text(encoding="utf-8").splitlines()
            rec = json.loads(lines[2])
            rec["branch"] = "B"
            lines[2] = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
            events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            from psyforge.archive import _sha256  # noqa: PLC2701

            meta_path = target / "meta.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["sha256"]["events.jsonl"] = _sha256(events_path.read_bytes())
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with self.assertRaises(ArchiveError):
                load(target)

    def test_missing_file(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "empty-run"
            target.mkdir()
            with self.assertRaises(ArchiveError):
                load(target)

    def test_interrupted_publication(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            parent = Path(tmp)
            target = parent / "run-e"
            self.assertFalse(target.exists())
            save(target, pair, metadata)
            self.assertTrue(target.exists())
            leftovers = [p.name for p in parent.iterdir() if p.name.startswith(".psyforge_tmp_")]
            self.assertEqual(leftovers, [])

    def test_hash_mismatch(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "run-f"
            save(target, pair, metadata)
            session_path = target / "session.json"
            session_path.write_text(session_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with self.assertRaises(ArchiveError):
                load(target)

    def test_metadata_extra_key(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        metadata["api_key"] = "secret"
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            with self.assertRaises(ArchiveError):
                save(Path(tmp) / "run-g", pair, metadata)

    def test_calls_must_be_sixteen(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        metadata["calls"] = metadata["calls"][:15]
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            with self.assertRaises(ArchiveError):
                save(Path(tmp) / "run-h", pair, metadata)

    def test_save_cleans_staging_on_failure(self):
        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            parent = Path(tmp)
            target = parent / "run-i"

            real_rename = os.rename

            def fail_rename(src, dst):
                if str(dst) == str(target):
                    raise OSError("simulated publish failure")
                return real_rename(src, dst)

            with unittest.mock.patch("psyforge.archive.os.rename", side_effect=fail_rename):
                with self.assertRaises(OSError):
                    save(target, pair, metadata)
            self.assertFalse(target.exists())
            self.assertFalse(any(p.name.startswith(".psyforge_tmp_") for p in parent.iterdir()))


if __name__ == "__main__":
    unittest.main()