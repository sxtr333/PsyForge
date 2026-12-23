"""PF4 trials: REF/LOCAL adapters, scenes v2, protocol v2 (offline)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "PF4"))

from psyforge.pf4.trials import (  # noqa: E402
    LOCAL_FRAMES_PER_ARM,
    REF_FRAMES_PER_ARM,
    TrialsError,
    build_next_protocol_v2,
    frame_bounds,
    iter_local_episodes,
    iter_ref_episodes,
    load_scenes_v2,
    summarize_local_journal,
    summarize_ref_journal,
    validate_protocol_v2,
    validate_scenes_v2,
    v2_deck,
    v2_forgetting_pair,
)
from psyforge.pf4.analysis import deck, target_for_event  # noqa: E402


def _turn(
    *,
    seed: int,
    arm: str,
    week: int,
    call: int,
    event_id: int,
    action: str,
    error: str | None = None,
) -> dict:
    row = dict(
        seed=seed,
        arm=arm,
        week=week,
        event_id=event_id,
        call=call,
    )
    if error:
        row["error"] = error
        row["match"] = None
        return row
    row["response"] = dict(
        action=action,
        line=f"реплика-{action}",
        note="заметка" if week < 5 else "",
    )
    row["match"] = int(action == target_for_event(event_id))
    return row


class TrialsSceneTests(unittest.TestCase):
    def test_scenes_bank_has_24_valid_entries(self) -> None:
        scenes = load_scenes_v2()
        validate_scenes_v2(scenes)
        self.assertEqual(len(scenes), 24)

    def test_paraphrases_differ_from_canonical(self) -> None:
        for scene in load_scenes_v2():
            for p in scene["paraphrases"]:
                self.assertNotEqual(p.strip(), scene["event"].strip())

    def test_v2_deck_picks_eight_distinct_ids(self) -> None:
        scenes = load_scenes_v2()
        d = v2_deck(3, scenes)
        self.assertEqual(len(d), 8)
        self.assertEqual(len(set(d)), 8)

    def test_memory_reset_fixture_same_visible_input(self) -> None:
        a, b = v2_forgetting_pair(7, "v2-05")
        self.assertEqual(a["exercise"], b["exercise"])
        self.assertEqual(a["scene_id"], b["scene_id"])
        self.assertEqual(a["journal"], b["journal"])
        original = [{"event": "Сдвиг смены", "line": "Уточним время?", "note": "Смена"}]
        kept, wiped = v2_forgetting_pair(7, "v2-05", original)
        self.assertEqual(kept["journal"], original)
        self.assertEqual(wiped, b)

    def test_protocol_v2_offline_budget(self) -> None:
        doc = build_next_protocol_v2()
        validate_protocol_v2(doc)
        self.assertEqual(doc["budget"]["generation_cap"], 6 * 4 * 8)
        deck = doc["schedule"]["deck"]
        dev = {scene for n in range(1, 6) for scene in deck[str(n)]}
        held = set(deck["6"])
        self.assertFalse(dev & held)
        deck["6"][0] = next(iter(dev))
        with self.assertRaises(TrialsError):
            validate_protocol_v2(doc)
        doc = build_next_protocol_v2()
        doc["split"]["holdout_seeds"] = [5]
        with self.assertRaisesRegex(TrialsError, "seed declarations"):
            validate_protocol_v2(doc)


class TrialsRefTests(unittest.TestCase):
    def test_ref_episodes_from_demo(self) -> None:
        ref = ROOT / "PF4" / "demo"
        summary = summarize_ref_journal(ref, seeds=[200000], strategies=["pause-ask-plan"])
        eps = summary["episodes"]
        self.assertEqual(summary["frames_per_arm"], REF_FRAMES_PER_ARM)
        self.assertEqual(len(eps), 16)
        self.assertEqual(eps[0]["origin"], "reference")
        self.assertEqual(eps[0]["frame_from"], 0)
        self.assertEqual(eps[0]["frame_to"], 1)
        self.assertTrue(all(e["valid"] for e in eps))

    def test_frame_bounds_local_vs_ref_length(self) -> None:
        self.assertEqual(frame_bounds(8), (14, 15))
        self.assertEqual(2 * 8, LOCAL_FRAMES_PER_ARM)
        self.assertEqual(2 * 16, REF_FRAMES_PER_ARM)


class TrialsLocalTests(unittest.TestCase):
    def test_local_episodes_from_turns(self) -> None:
        seed = 47001
        order = deck(seed)
        rows: list[dict] = []
        call = 1
        for arm in ("C", "A", "B"):
            for week in range(1, 9):
                eid = order[week - 1]
                rows.append(
                    _turn(
                        seed=seed,
                        arm=arm,
                        week=week,
                        call=call,
                        event_id=eid,
                        action=target_for_event(eid),
                    )
                )
                call += 1
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "local"
            local.mkdir()
            (local / "turns.jsonl").write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                encoding="utf-8",
            )
            (local / "progress.json").write_text(
                json.dumps(
                    dict(reserved=len(rows), limit=96, state="COMPLETE"),
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            summary = summarize_local_journal(local)
            self.assertEqual(summary["attempted_calls"], 24)
            self.assertEqual(len(summary["episodes"]), 24)
            self.assertTrue(all(e["valid"] for e in summary["episodes"]))

    def test_salvage_preserves_order_and_missing(self) -> None:
        seed = 47002
        order = deck(seed)
        rows = [
            _turn(
                seed=seed,
                arm="C",
                week=1,
                call=1,
                event_id=order[0],
                action="listen",
            ),
            _turn(
                seed=seed,
                arm="C",
                week=2,
                call=2,
                event_id=order[1],
                action="bad",
                error="schema",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "local"
            local.mkdir()
            (local / "turns.jsonl").write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                encoding="utf-8",
            )
            (local / "progress.json").write_text(
                json.dumps(dict(reserved=2, state="PARTIAL"), ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            eps = list(iter_local_episodes(local, salvage=True))
            self.assertEqual(len(eps), 2)
            self.assertTrue(eps[0]["valid"])
            self.assertFalse(eps[1]["valid"])
            self.assertEqual(eps[1]["missing_reason"], "schema")

    def test_duplicate_call_sequence_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "local"
            local.mkdir()
            (local / "turns.jsonl").write_text(
                json.dumps(
                    dict(seed=47001, arm="C", week=1, event_id=0, call=1, response=dict(action="listen", line="x", note="n")),
                    ensure_ascii=False,
                )
                + "\n"
                + json.dumps(
                    dict(seed=47001, arm="C", week=2, event_id=1, call=3, response=dict(action="ask", line="y", note="")),
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(TrialsError):
                list(iter_local_episodes(local))


if __name__ == "__main__":
    unittest.main()