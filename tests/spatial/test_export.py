"""spatial_export from Pair + archive round-trip."""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pfkit.contracts import Pair

from psyforge import archive
from psyforge.spatial_io import hash_session_bytes, load_document
from psyforge.spatial_export import pair_to_spatial_document

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "pfkit" / "examples"


class SpatialExportTests(unittest.TestCase):
    def test_pair_export_matches_session_ticks(self) -> None:
        pair = Pair.model_validate_json((EXAMPLES / "pair.json").read_bytes())
        session = archive.export_session(pair)
        session_bytes = json.dumps(session, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        digest = hash_session_bytes(session_bytes)
        doc = pair_to_spatial_document(pair, run_id="export-test", session_sha256=digest)
        self.assertEqual(len(doc.branches.A), len(pair.a))
        self.assertEqual(len(doc.branches.B), len(pair.b))
        for i, snap in enumerate(doc.branches.A):
            self.assertEqual(snap.tick, i)

    def test_save_with_spatial_from_export(self) -> None:
        from tests.archive.test_archive import _calls_for_pair, _metadata_for, _fixture_pair

        pair = _fixture_pair()
        metadata = _metadata_for(pair)
        session = archive.export_session(pair)
        session_bytes = json.dumps(session, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        digest = hash_session_bytes(session_bytes)
        doc = pair_to_spatial_document(
            pair,
            run_id=metadata["run_id"],
            session_sha256=digest,
        )
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "run-objects"
            archive.save(target, pair, metadata, spatial=doc)
            load_document(target / "spatial.json", session_path=target / "session.json")


if __name__ == "__main__":
    unittest.main()