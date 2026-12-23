import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from tools.pf150_release import CAPTURE_CONTEXT, check_captures, recording_fingerprints


def _chunk(kind, payload=b""):
    value = kind + payload
    return struct.pack(">I", len(payload)) + value + struct.pack(">I", zlib.crc32(value))


def _png(width, height, gray):
    header = struct.pack(">2I5B", width, height, 8, 0, 0, 0, 0)
    pixels = zlib.compress((b"\0" + bytes([gray]) * width) * height)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", pixels) + _chunk(b"IEND")


class CaptureEvidenceTests(unittest.TestCase):
    size = "8x4"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.rows = {}
        experiments = {"reference": "REF-v1", "ollama": "LOCAL-v1.1", "story": "roman-fork-" + "0" * 64}
        for i, (mode, (origin, seed, step, arms, source)) in enumerate(CAPTURE_CONTEXT.items()):
            file = f"{self.size}-{mode}.png"
            self.rows[mode] = {
                "mode": mode, "file": file, "origin": origin, "seed": seed, "step": step,
                "frame_from": step * 2 - 2, "frame_to": step * 2 - 1, "arms": arms,
                "panel_source": source, "lab_data_sha256": "1" * 64, "experiment": experiments[origin],
                "views": [{"arm": arm, "event_id": f"E{step:03d}", "reply": "Текст",
                           "attempt_ref": "attempts/001.json", "request_sha": "2" * 64} for arm in arms],
            }
            (self.folder / file).write_bytes(_png(8, 4, i))
        self.write_manifest()

    def write_manifest(self):
        (self.folder / f"frames-{self.size}.json").write_text(json.dumps(list(self.rows.values())), encoding="utf-8")

    def test_hashes_required_pngs_and_context(self):
        result = check_captures(self.folder, self.size)
        self.assertEqual(result["size"], [8, 4])
        self.assertEqual(set(result["frames"]), set(CAPTURE_CONTEXT))
        self.assertEqual(len(result["frames"]["local"]["png_sha256"]), 64)

    def test_rejects_wrong_resolution_and_copied_screenshot(self):
        screenshot = self.folder / self.rows["ref13-b"]["file"]
        screenshot.write_bytes(_png(4, 8, 0))
        with self.assertRaisesRegex(ValueError, "wrong dimensions"):
            check_captures(self.folder, self.size)
        screenshot.write_bytes((self.folder / self.rows["ref13-a"]["file"]).read_bytes())
        with self.assertRaisesRegex(ValueError, "reuses a previous PNG"):
            check_captures(self.folder, self.size)

    def test_rejects_wrong_map_and_missing_qwen_attempt(self):
        self.rows["ref13-map"]["panel_source"] = "P-01"
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "ref13-map: wrong"):
            check_captures(self.folder, self.size)
        self.rows["ref13-map"]["panel_source"] = "R-01"
        self.rows["local"]["views"][1]["request_sha"] = None
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "lacks LOCAL-v1.1 attempt provenance"):
            check_captures(self.folder, self.size)

    def test_rejects_mismatched_simulator_fork(self):
        self.rows["life-consequence"]["experiment"] = "roman-fork-" + "3" * 64
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "not an event in the same simulated fork"):
            check_captures(self.folder, self.size)


class RecordingIntegrityTests(unittest.TestCase):
    def test_detects_new_deleted_and_modified_records_but_ignores_previews(self):
        with tempfile.TemporaryDirectory() as name:
            archive, local = (Path(name) / suffix for suffix in ("archive", "v11"))
            (archive / "local").mkdir(parents=True)
            (local / "attempts").mkdir(parents=True)
            journal = archive / "local/turns.jsonl"
            journal.write_bytes(b"{}\n")
            attempt = local / "attempts/001.json"
            attempt.write_bytes(b"{}")
            before = recording_fingerprints(archive, local)
            (archive / "preview.png").write_bytes(b"image")
            (local / "progress.json.temp").write_bytes(b"temporary")
            self.assertEqual(before, recording_fingerprints(archive, local))
            journal.write_bytes(b'{"modified":true}\n')
            attempt.unlink()
            (local / "attempts/002.json").write_bytes(b"{}")
            after = recording_fingerprints(archive, local)
            self.assertNotEqual(before["archive/local/turns.jsonl"], after["archive/local/turns.jsonl"])
            self.assertEqual(set(before) - set(after), {"local-v11/attempts/001.json"})
            self.assertEqual(set(after) - set(before), {"local-v11/attempts/002.json"})
