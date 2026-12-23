import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from psyforge.pf4 import pf150_story as story


def _at(record: dict, step: int) -> dict:
    return record["events"][step - 1]


class StoryRecordTest(unittest.TestCase):
    def test_calendar_is_shared_across_three_isolated_twenty_event_journals(self):
        branches = {arm: story.build_story_record(arm) for arm in story.ARMS}
        for arm, rec in branches.items():
            with self.subTest(arm=arm):
                self.assertEqual(rec, story.build_story_record(arm))
                rows = rec["events"]
                self.assertEqual(len(rows), 20)
                self.assertEqual([r["scene_type"] for r in rows],
                                 ["session", "home", "work", "consequence"] * 4 + ["check"] * 4)
                for other in branches.values():
                    self.assertEqual(rec["schedule_hash"], other["schedule_hash"])
                    for row, slot in zip(rows, other["events"], strict=True):
                        for k in ("event_id", "title", "scene_type", "location", "partner_id",
                                  "observation", "observed_by"):
                            self.assertEqual(row[k], slot[k])
                self.assertTrue(all(r["exercise"] is None for r in rows[16:]))
                self.assertTrue(all(r["source"] == "Сценарий · симулятор" for r in rows))
                for r in rows:
                    self.assertEqual(r["provenance"]["kind"], "authored")
                    self.assertTrue(all(c["event_id"] < r["event_id"] for c in r["causes"]))
                    self.assertTrue(all(fact["event_id"] <= r["event_id"] for fact in r["available_information"]))
        branches["A"]["events"][1]["decision"]["line"] = "Только изменение временного объекта."
        self.assertNotEqual(branches["C"], branches["A"])
        self.assertEqual(branches["B"], story.build_story_record("B"))

    def test_same_action_different_utterance_and_branch_local_exact_memory(self):
        c, a, b = [story.build_story_record(arm) for arm in story.ARMS]
        self.assertEqual(_at(c, 2)["decision"]["action"], _at(a, 2)["decision"]["action"])
        self.assertNotEqual(_at(c, 2)["decision"]["line"], _at(a, 2)["decision"]["line"])
        self.assertEqual(_at(c, 3), _at(a, 3))  # Different phrasing didn't assign a different shift or task.
        self.assertNotEqual(_at(a, 2)["decision"]["action"], _at(b, 2)["decision"]["action"])
        for rec in (c, a, b):
            for home, consequence, next_session in ((2, 4, 5), (6, 8, 9), (10, 12, 13), (14, 16, 17)):
                own_quote = _at(rec, home)["decision"]["line"]
                note = _at(rec, consequence)["note"]
                row = _at(rec, next_session)
                self.assertEqual(note["quote"], own_quote)
                self.assertEqual(note["seen_by"], ["roman"])
                self.assertEqual(row["memory_links"][0],
                                 {"event_id": _at(rec, home)["event_id"], "note_event_id": note["event_id"],
                                  "quote": own_quote, "owner": "roman"})
                self.assertIn(own_quote, row["follow_up"])
                self.assertNotIn(own_quote, row["prompt_visible"])
                self.assertNotIn(note["text"], row["follow_up"])
                self.assertTrue(any(fact["event_id"] == note["event_id"] and fact["seen_by"] == ["roman"]
                                    for fact in row["available_information"]))

    def test_turning_memory_off_preserves_outside_events_obligations_and_home_notes(self):
        a = story.build_story_record("A")
        no_memory = story.build_story_record("A", use_memory=False)
        self.assertNotEqual(a["id"], no_memory["id"])
        self.assertEqual(a["schedule_hash"], no_memory["schedule_hash"])
        self.assertEqual(a["summary"], no_memory["summary"])
        self.assertEqual(a["state"], no_memory["state"])
        self.assertEqual([row["step"] for row, other in zip(a["events"], no_memory["events"], strict=True)
                          if row != other], [5, 9, 13, 17])
        self.assertTrue(all(not row["memory_links"] for row in no_memory["events"]))

    def test_summary_does_not_count_an_open_question_as_a_broken_promise(self):
        c, a, b = [story.build_story_record(arm) for arm in story.ARMS]
        self.assertEqual(c["summary"]["settled_promises"], 1)
        self.assertEqual(c["summary"]["fulfilled_promises"], 1)
        self.assertEqual(c["summary"]["missed_promises"], 0)
        self.assertEqual(a["summary"]["missed_promises"], 1)
        self.assertEqual(b["summary"]["missed_promises"], 1)
        self.assertTrue(all(len(r["summary"]["open_questions"]) >= 2 for r in (c, a, b)))
        self.assertTrue(all(r["summary"]["accepted_refusals"] == 5 for r in (c, a, b)))
        pause = story.fork_story("A", 20, "pause")
        self.assertEqual(pause["summary"]["accepted_refusals"], 4)
        self.assertEqual(pause["summary"]["unanswered_refusals"], 1)


class StoryForkTest(unittest.TestCase):
    def test_fork_recalculates_only_rows_whose_inputs_changed(self):
        base = story.build_story_record("B")
        with patch.object(story, "_event", wraps=story._event) as compute:
            data = story._record("B", base=base, step=2, action="ask")
        self.assertEqual([call.args[0]["step"] for call in compute.call_args_list], [2, 3, 4, 5, 18])
        self.assertEqual(_at(data, 3)["decision"]["action"], "respect")
        self.assertFalse(any(c["field"] == "evening.promise" for c in _at(data, 3)["state_changes"]))
        self.assertEqual(_at(data, 2)["item"]["owner"], None)
        self.assertEqual(_at(data, 2)["item"]["zone"], "shared")
        self.assertEqual(_at(data, 4)["item"], _at(data, 2)["item"])
        self.assertEqual(_at(base, 2)["item"]["zone"], "mother")
        fork = story.fork_story("B", 2, "ask")
        self.assertEqual(fork["changed_steps"], [2, 3, 4, 5, 18])
        self.assertEqual(fork["events"][:1], base["events"][:1])
        canonical_prefix = json.dumps(base["events"][:1], ensure_ascii=False, sort_keys=True,
                                      separators=(",", ":"), allow_nan=False)
        self.assertEqual(fork["prefix_hash"], hashlib.sha256(canonical_prefix.encode()).hexdigest())
        self.assertEqual(base, story.build_story_record("B"))
        for rec in (base, fork):
            self.assertEqual(rec["schedule_hash"], base["schedule_hash"])
            self.assertEqual(_at(rec, 5)["memory_links"][0]["quote"], _at(rec, 2)["decision"]["line"])
        self.assertNotIn(_at(base, 2)["decision"]["line"], _at(fork, 5)["follow_up"])

    def test_every_available_choice_matches_full_rebuild_with_same_calendar(self):
        # Compare dependency-gated replay to the independent reducer path.
        count = 0
        for arm in story.ARMS:
            base = story.build_story_record(arm)
            for row in base["events"]:
                for choice in row["available_actions"]:
                    action = choice["action"]
                    if action == row["decision"]["action"]:
                        continue
                    step = row["step"]
                    with self.subTest(arm=arm, step=step, action=action):
                        fork = story.fork_story(arm, step, action)
                        direct = story._record(arm, step=step, action=action)
                        self.assertEqual(fork["events"], direct["events"])
                        self.assertEqual(fork["state"], direct["state"])
                        self.assertEqual(fork["events"][:step - 1], base["events"][:step - 1])
                        self.assertEqual(fork["schedule_hash"], base["schedule_hash"])
                        self.assertEqual(fork["changed_steps"][0], step)
                        for new, old in zip(fork["events"], base["events"], strict=True):
                            self.assertEqual(new["observation"], old["observation"])
                        count += 1
        self.assertEqual(count, 32)

    def test_evidence_keeps_original_and_alternative_provenance(self):
        fork = story.fork_story("B", 3, "wait")
        explanation = story.explain_fork(fork, 5)
        self.assertTrue(explanation["changed"])
        self.assertEqual(explanation["fork"]["record_id"], fork["id"])
        self.assertEqual(explanation["base"]["record_id"], fork["base_record_id"])
        self.assertEqual([r["event_id"] for r in explanation["base"]["events"]], ["E002", "E003", "E004", "E005"])
        self.assertEqual([r["event_id"] for r in explanation["fork"]["events"]], ["E002", "E003", "E004", "E005"])
        self.assertIn("не отправлено", explanation["fork"]["events"][1]["follow_up"])
        self.assertIn("Сообщение маме", explanation["base"]["events"][1]["follow_up"])
        self.assertFalse(story.explain_fork(fork, 7)["changed"])

    def test_non_decisions_invalid_and_same_actions_do_not_make_forks(self):
        for arm, step, action in [("X", 2, "ask"), ("B", 3, "notify"), ("A", 3, "notify"),
                                  ("C", 1, "ask"), ("C", 0, "ask"), ("B", True, "wait"),
                                  ("B", 2, "print-motive")]:
            with self.subTest(arm=arm, step=step, action=action), self.assertRaises(ValueError):
                story.fork_story(arm, step, action)


class StoryProjectionAndStoreTest(unittest.TestCase):
    def test_view_contract_uses_story_provenance_with_two_frames_per_episode(self):
        exp, records = story.build_story_experiment()
        self.assertEqual(exp["origin"], "story")
        self.assertEqual(exp["source_label"], "Сценарий · симулятор")
        self.assertEqual(exp["weekly"], {})
        self.assertNotIn("reserved", exp)
        self.assertEqual(len(exp["episodes"]), 60)
        rec = records[str(story.SEED)]
        self.assertEqual(len(rec["roles"]), 3)
        for ep in exp["episodes"]:
            self.assertEqual(ep["origin"], "story")
            self.assertIsNone(ep["match"])
            self.assertEqual((ep["frame_from"], ep["frame_to"]), (2 * ep["step"] - 2, 2 * ep["step"] - 1))
            setup, answer = rec["branches"][ep["arm"]][ep["frame_from"]:ep["frame_to"] + 1]
            self.assertEqual((setup["line"], answer["line"]), (ep["prompt_visible"], ep["response_text"]))
            self.assertEqual(answer["role_labels"][answer["present_roles"][1]], ep["partner"])
            for frame in (setup, answer):
                self.assertIn(frame["speaker"], rec["roles"])
                self.assertEqual(len(frame["poses"]), 3)
                self.assertLessEqual(len(frame["line"]), 300)
        renamed = {"C": "0", "A": "1", "B": "2"}
        with patch.object(story, "LABELS", renamed):
            other, other_records = story.build_story_experiment()
        self.assertEqual(other["episodes"], exp["episodes"])
        self.assertEqual(other_records, records)

    def test_append_only_store_roundtrips_and_ignores_damaged_neighbors(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = story.StoryForkStore(tmp)
            first = story.fork_story("B", 2, "ask")
            second = story.fork_story("B", 2, "defer")
            with ThreadPoolExecutor(max_workers=4) as threads:
                paths = list(threads.map(store.save, [first] * 4))
            self.assertEqual(len(set(paths)), 1)
            first_path = paths[0]
            raw = first_path.read_bytes()
            before_mtime = first_path.stat().st_mtime_ns
            store.save(first)
            self.assertEqual(first_path.stat().st_mtime_ns, before_mtime)
            reopened = story.StoryForkStore(tmp)
            self.assertEqual(reopened.load(first["id"]), first)
            second_path = store.save(second)
            second_path.write_text("{", encoding="utf-8")
            with self.assertRaises(ValueError):
                store.save(second)
            self.assertEqual(second_path.read_text(encoding="utf-8"), "{")
            records, warnings = reopened.list()
            self.assertEqual(records, [first])
            self.assertEqual(len(warnings), 1)
            self.assertEqual(first_path.read_bytes(), raw)
            with self.assertRaises(ValueError):
                reopened.load("../archive")
            self.assertEqual(len(list(Path(tmp).iterdir())), 2)

    def test_unreadable_fork_format_does_not_stop_loading_its_neighbor(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = story.StoryForkStore(tmp)
            intact = story.fork_story("A", 2, "agree")
            broken = story.fork_story("A", 2, "defer")
            intact_path = store.save(intact)
            broken_path = store.save(broken)
            original = intact_path.read_bytes()
            for payload in (b"{", b'"\xff"', b"[" * 10_000 + b"]" * 10_000):
                with self.subTest(payload=payload[:8]):
                    broken_path.write_bytes(payload)
                    records, warnings = store.list()
                    self.assertEqual(records, [intact])
                    self.assertEqual(warnings, [f"{broken_path.name}: Файл развилки повреждён или имеет нечитаемый формат"])
                    with self.assertRaisesRegex(ValueError, "не перезаписан"):
                        store.save(broken)
                    self.assertEqual(broken_path.read_bytes(), payload)
                    self.assertEqual(intact_path.read_bytes(), original)

    def test_original_and_fork_records_are_view_ready_and_restart_through_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper = Path(story.__file__).resolve()
            cmd = [sys.executable, "-I", "-B", str(helper), "--store", tmp]
            env = {**os.environ, "PYTHONPATH": "/nonexistent"}
            made = subprocess.run(cmd + ["fork", "B", "2", "ask"], env=env, cwd=tmp,
                                  check=True, capture_output=True, text=True)
            self.assertTrue(made.stdout.isascii())  # Godot may split stdout inside a UTF-8 byte sequence.
            payload = json.loads(made.stdout)
            exp, records = payload["experiment"], payload["records"]
            fork = exp["fork"]
            self.assertEqual(fork["base_arm"], "B")
            self.assertEqual(exp["condition_labels"], {"A": "Как было · B", "B": "Мой вариант"})
            branches = records[str(story.SEED)]["branches"]
            self.assertEqual(len(branches["A"]), 40)
            self.assertEqual(len(branches["B"]), 40)
            self.assertEqual(branches["A"][2], branches["B"][2])  # Same situation before the fork's decision.
            self.assertIsNone(branches["A"][2]["item"])
            self.assertEqual(branches["A"][3]["item"]["zone"], "mother")
            self.assertEqual(branches["B"][3]["item"]["zone"], "shared")
            original, alternative = [e for e in exp["episodes"] if e["step"] == 2]
            self.assertEqual((original["action"], alternative["action"]), ("agree", "ask"))
            self.assertNotEqual(original["record_id"], alternative["record_id"])
            opened = subprocess.run(cmd + ["open", fork["id"]], env=env, cwd=tmp,
                                    check=True, capture_output=True, text=True)
            self.assertEqual(opened.stdout, made.stdout)
            listed = subprocess.run(cmd + ["list"], env=env, cwd=tmp,
                                    check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(listed.stdout)["forks"], [fork])
            why = subprocess.run(cmd + ["why", fork["id"], "5"], env=env, cwd=tmp,
                                 check=True, capture_output=True, text=True)
            self.assertTrue(json.loads(why.stdout)["changed"])

    def test_archive_path_and_tampered_fork_are_rejected(self):
        with self.assertRaises(ValueError):
            story.StoryForkStore(story.REPO_ROOT / "runs/pf4-20261213-182300")
        with tempfile.TemporaryDirectory() as tmp:
            store = story.StoryForkStore(tmp)
            fork = story.fork_story("B", 2, "ask")
            file = store.save(fork)
            tampered = {**fork, "prefix_hash": "0" * 64}
            file.write_text(json.dumps(tampered), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "хешу"):
                store.load(fork["id"])

    @unittest.skipUnless(os.environ.get("GODOT_BIN"), "GODOT_BIN not set")
    def test_native_bridge_roundtrip_and_room_contract(self):
        source = """extends SceneTree
const BRIDGE := preload("res://pf4_lab/story_panel.gd")
const CONTRACT := preload("res://pf4_room/case_contract.gd")
func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var bridge := BRIDGE.new()
	bridge.store_directory = args[0]
	var existing := bridge.list_forks()
	if not existing.get("ok", false):
		push_error(str(existing))
		quit(1)
		return
	var response := bridge.commit_fork("B", 2, "ask") if args.size() == 1 else bridge.open_fork(args[1])
	if not response.get("ok", false):
		push_error(str(response))
		quit(2)
		return
	var id := str(response.experiment.id)
	var room := CONTRACT.validate_session(response.records["150001"])
	var why := bridge.explain(id, 5)
	if not room.ok or room.steps != 40 or not why.get("changed", false):
		push_error(str(room) + " / " + str(why))
		quit(3)
		return
	if args.size() > 1 and (existing.forks.size() != 1 or str(existing.forks[0].id) != id):
		push_error(str(existing))
		quit(4)
		return
	print("STORY_BRIDGE_OK " + id)
	quit(0)
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_story.gd"
            path.write_text(source, encoding="utf-8")
            store = str(Path(tmp) / "forks")
            command = [os.environ["GODOT_BIN"], "--headless", "--path", str(story.REPO_ROOT / "PsyForgeWhite"),
                       "--script", str(path), "--", store]
            made = subprocess.run(command, timeout=15, capture_output=True, text=True)
            self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
            fork = story.fork_story("B", 2, "ask")
            marker = f"STORY_BRIDGE_OK {fork['id']}"
            self.assertIn(marker, made.stdout)
            opened = subprocess.run(command + [fork["id"]], timeout=15, capture_output=True, text=True)
            self.assertEqual(opened.returncode, 0, opened.stdout + opened.stderr)
            self.assertIn(marker, opened.stdout)


if __name__ == "__main__":
    unittest.main()
