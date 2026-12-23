"""Synthetic PF6 archive tests (temp dirs only)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from psyforge.pf6 import archive, catalog, paths


def _sha(record: dict) -> dict:
    body = {k: v for k, v in record.items() if k != "sha"}
    record = dict(record)
    record["sha"] = archive.digest(body)
    return record


def _attempt(i: int, prev: str, key, actor: str, action: str, line: str) -> dict:
    raw = {"done": True, "model": "qwen2.5:7b-instruct", "message": {"content": json.dumps({"action": action, "line": line}, ensure_ascii=False)}}
    item = {
        "id": i,
        "key": key,
        "actor": actor,
        "retry": 0,
        "prev": prev,
        "request_sha": "0" * 64,
        "status": "accepted",
        "raw": raw,
        "wall_ms": 100,
    }
    item["hash"] = archive.digest(item)
    return item


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.out = Path(self._td.name)
        self.study = self.out / "study"
        self.study.mkdir(parents=True)
        (self.study / "attempts").mkdir()

    def _write_spatial_s(self) -> dict:
        events = [
            {"id": 1, "wave": 1, "actor": "world", "line": "topic", "action": "open", "attempt": None, "source": "system", "start_ms": 0, "end_ms": 100},
            {"id": 2, "wave": 1, "actor": "client", "line": "Ставлю образ ответственности слева.", "action": "place", "attempt": 1, "source": "local", "start_ms": 100, "end_ms": 200, "role": "Ответственность", "figures": {"Ответственность": "слева"}},
            {"id": 3, "wave": 1, "actor": "representative", "line": "Слева тесно, чувствую давление от стены.", "action": "observe", "attempt": 2, "source": "local", "start_ms": 200, "end_ms": 400, "role": "Ответственность", "figures": {"Ответственность": "слева"}},
            {"id": 4, "wave": 1, "actor": "client", "line": "Для меня это про то, что решение всё равно на мне.", "action": "speak", "attempt": 3, "source": "local", "start_ms": 400, "end_ms": 600, "figures": {"Ответственность": "слева"}},
            {"id": 5, "wave": 1, "actor": "system", "line": "Роли сняты.", "action": "close", "attempt": None, "source": "system", "start_ms": 600, "end_ms": 700, "figures": {}},
        ]
        record = _sha(
            {
                "origin": "local",
                "seed": 61001,
                "arm": "S",
                "events": events,
                "measures": {},
                "state": "complete",
                "summary": {"waves": [], "changes": [], "spatial": True},
            }
        )
        (self.study / "61001-S.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        a1 = _attempt(1, "0" * 64, [61001, "S", 1, 0], "client", "place", events[1]["line"])
        (self.study / "attempts" / "0001.json").write_text(json.dumps(a1), encoding="utf-8")
        a2 = _attempt(2, a1["hash"], [61001, "S", 1, 1], "representative", "observe", events[2]["line"])
        (self.study / "attempts" / "0002.json").write_text(json.dumps(a2), encoding="utf-8")
        a3 = _attempt(3, a2["hash"], [61001, "S", 1, 2], "client", "speak", events[3]["line"])
        (self.study / "attempts" / "0003.json").write_text(json.dumps(a3), encoding="utf-8")
        return record

    def test_verify_chain_and_spatial(self):
        record = self._write_spatial_s()
        self.assertTrue(archive.detect_spatial_meeting(record["events"]))
        self.assertEqual(archive.verify_chain(self.study), [])
        arch = archive.load_run(self.out, verify=True, check_attempts=True)
        self.assertEqual(len(arch.records), 1)
        meetings = archive.list_meetings(arch)
        row = next(m for m in meetings if m["seed"] == 61001 and m["arm"] == "S" and m["wave"] == 1)
        self.assertTrue(row["spatial"])
        self.assertEqual(row["status"], archive.STATUS_COMPLETE)

    def test_event_address(self):
        addr = archive.event_address(61001, "S", 1, 4, 3)
        self.assertEqual(addr, {"seed": 61001, "arm": "S", "wave": 1, "id": 4, "attempt": 3})

    def test_load_bundle_and_snapshot(self):
        self._write_spatial_s()
        bundle = catalog.load_bundle(self.out)
        self.assertIn("records", bundle)
        self.assertEqual(bundle["default_pick"]["pick_reason"], "complete_local_spatial_s")
        snap = archive.snapshot_at(bundle["records"][0], 350)
        self.assertEqual(snap["speaker"], "representative")
        self.assertIn("Ответственность", snap["figures"])

    def test_default_pick_fallback_d(self):
        events = [
            {"id": 1, "wave": 1, "actor": "world", "line": "t", "action": "open", "attempt": None, "source": "system", "start_ms": 0, "end_ms": 50},
            {"id": 2, "wave": 1, "actor": "client", "line": "Короткий ответ без фигур.", "action": "speak", "attempt": None, "source": "local", "start_ms": 50, "end_ms": 150},
            {"id": 3, "wave": 1, "actor": "system", "line": "ok", "action": "close", "attempt": None, "source": "system", "start_ms": 150, "end_ms": 200},
        ]
        rec = _sha({"origin": "local", "seed": 61002, "arm": "D", "events": events, "measures": {}, "state": "complete", "summary": {}})
        (self.study / "61002-D.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        bundle = catalog.load_bundle(self.out)
        self.assertEqual(bundle["default_pick"]["arm"], "D")

    def test_meeting_events_bridge(self):
        from psyforge.pf6 import meeting_events, snapshot_at

        self._write_spatial_s()
        evs = meeting_events(61001, "S", self.out)
        self.assertEqual(len(evs), 5)
        snap = snapshot_at(61001, "S", 500, self.out)
        self.assertEqual(snap["line"], evs[3]["line"])

    def test_places(self):
        self.assertEqual(paths.PLACES["слева"], [-1.6, -0.6])


if __name__ == "__main__":
    unittest.main()