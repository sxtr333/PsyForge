"""Replay, paired controls, exact-source links, and crash-safe save tests."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import os
import unittest

from psyforge.pf5 import branches, world


def play(state, *commands):
    for command in commands:
        state = world.reduce(state, *command) if isinstance(command, tuple) else world.reduce(state, command)
    return state


def at_question(chapter="S01", **kwargs):
    return play(world.initial_state(chapter, **kwargs), "begin", "note_lateness" if chapter == "S01" else "opening",
                "offer_figures", "no_figures")


def at_w2(**kwargs):
    return play(at_question(**kwargs), "question_a", "ask", "acknowledge_lateness", "keep_placement",
                "close_meeting", "advance_world")


def by_action(state, action):
    return next(event for event in state["events"] if event["action"] == action)


class BranchTests(unittest.TestCase):
    def test_completed_demo_pairs_have_common_world_but_branch_only_custody(self):
        on, wait = branches.demonstration_pair(channel=True)
        off, other_off = branches.demonstration_pair(channel=False)
        for a, b in ((on, wait), (off, other_off)):
            self.assertTrue(branches.verify(a))
            self.assertTrue(branches.verify(b))
            self.assertEqual(a["world_hash"], b["world_hash"])
            shared = branches.common_prefix(a, b)
            self.assertEqual(shared["hash"], a["prefix_hash"])
            self.assertEqual(shared["hash"], b["prefix_hash"])
            self.assertEqual(shared["count"], by_action(a, "contact")["ordinal"] - 1)
            self.assertEqual(a["events"][:shared["count"]], b["events"][:shared["count"]])
            self.assertEqual(a["memory"], b["memory"])
            self.assertEqual([e["outcome"] for e in a["events"] if e["type"] == "world"],
                             [e["outcome"] for e in b["events"] if e["type"] == "world"])
            self.assertFalse(a["facts"]["time_confirmed"])
            self.assertFalse(b["facts"]["time_confirmed"])
        self.assertNotEqual(on["world_hash"], off["world_hash"])
        self.assertEqual(on["objects"]["receipt"]["holder"], "client")
        self.assertEqual(on["objects"]["request"]["holder"], "staff")
        self.assertIsNone(wait["objects"]["receipt"]["holder"])
        self.assertIsNone(wait["objects"]["request"]["holder"])
        for state in (off, other_off):
            self.assertEqual(state["objects"]["request"]["status"], "undelivered")
            self.assertIsNone(state["objects"]["receipt"]["holder"])
            self.assertEqual(by_action(state, "check_delivery")["type"], "undelivered")
        self.assertTrue(all(value is None for value in branches.compare(off, other_off)["first_difference"].values()))

    def test_fork_before_existing_command_changes_only_suffix(self):
        base = at_w2()
        main = play(base, "contact", "check_delivery", "advance_world", "skip_return")
        first = by_action(main, "contact")
        variant = branches.fork(main, before_id=first["id"], branch_id="wait")
        self.assertEqual(variant["events"], base["events"])
        self.assertEqual(variant["parent_id"], main["branch_id"])
        self.assertEqual(variant["fork_before"], first["id"])
        self.assertEqual(variant["phase"], "outside_choice")
        self.assertEqual(variant["prefix_hash"], branches.prefix_hash(base["events"]))
        self.assertEqual(branches.fork(main, first["ordinal"], branch_id="wait"), variant)
        self.assertEqual(branches.fork(main, before_id=first["id"]), branches.fork(main, before_id=first["id"]))
        peer = play(variant, "wait", "advance_world", "skip_return")
        left, right = branches.replay(main), branches.replay(peer)
        self.assertEqual(left, main)
        self.assertEqual(right, peer)
        self.assertEqual(branches.replay(main, base["current_event_id"]), base)
        self.assertEqual(branches.replay(peer, base["current_event_id"]), variant)
        self.assertNotEqual(peer["content_hash"], main["content_hash"])
        with self.assertRaises(ValueError):
            branches.fork(peer, first["id"])
        with self.assertRaises(branches.BranchError):
            branches.fork(main, main["events"][0]["id"])

    def test_nested_fork_can_erase_a_prior_branch_suffix(self):
        main = play(at_question(), "question_a", "hold")
        left = branches.fork(main, by_action(main, "hold")["id"], branch_id="left")
        left = play(left, "ask", "acknowledge_lateness", "keep_placement", "close_meeting")
        replacement = branches.fork(left, by_action(left, "question_a")["id"], branch_id="new")
        self.assertEqual(replacement["parent_id"], "left")
        self.assertIsNone(replacement["question"])
        self.assertEqual(len(replacement["segments"]), 1)
        replayed = play(replacement, "question_b", "hold")
        self.assertTrue(branches.verify(replayed))
        with self.assertRaises(branches.BranchError):
            branches.fork(left, branch_id="left")

    def test_other_branch_cannot_supply_a_memory_reference(self):
        shared = at_question()
        left = play(branches.fork(shared, branch_id="left"), "question_a", "hold")
        right = play(branches.fork(shared, branch_id="right"), "question_a", "hold")
        self.assertEqual(left["events"][-1]["line"], right["events"][-1]["line"])
        self.assertNotEqual(left["current_event_id"], right["current_event_id"])
        right = play(right, "keep_placement", "close_meeting", "advance_world", "wait", "advance_world",
                     "enter_return")
        with self.assertRaises(world.WorldError):
            world.reduce(right, "permit_memory", {"event_id": left["current_event_id"]})
        recalled = play(right, "permit_memory", "recall")
        self.assertEqual(recalled["memory"]["event_id"], by_action(right, "hold")["id"])

    def test_causal_explanation_and_alignment(self):
        main, alt = branches.demonstration_pair(channel=True)
        send, receipt = by_action(main, "contact"), by_action(main, "check_delivery")
        note = branches.explain(main, receipt["id"], other=alt)
        self.assertEqual(note["chain"], [send["id"], receipt["id"]])
        self.assertEqual(note["status"], "linked")
        self.assertEqual(branches.explain(main, by_action(main, "recall")["id"], other=alt)["status"], "unlinked")
        blocked, _ = branches.demonstration_pair(channel=False)
        self.assertEqual(branches.explain(main, receipt["id"], other=blocked)["status"], "different_world")
        comparison = branches.compare(main, alt)
        self.assertEqual(comparison["first_difference"]["action"]["left"], send["id"])
        self.assertTrue(any(row["world_id"] == "W3" and row["left"] and row["right"] for row in comparison["aligned"]))
        self.assertTrue(comparison["same_words_different_state"])

    def test_equal_events_after_a_fork_are_not_a_changed_action(self):
        state = at_question()
        common_commands = ("question_a", "hold", "keep_placement", "close_meeting", "advance_world")
        main = play(branches.fork(state, branch_id="main"), *common_commands, "contact", "check_delivery")
        peer = play(branches.fork(state, branch_id="wait"), *common_commands, "wait")
        receipt = by_action(main, "check_delivery")
        self.assertEqual(branches.explain(main, receipt["id"], other=peer)["chain"],
                         [by_action(main, "contact")["id"], receipt["id"]])

    def test_identical_words_with_different_action_codes_alter_facts(self):
        shared = at_w2()
        line = "Я приму решение сейчас."
        left = play(branches.fork(shared, branch_id="left"), ("contact", {"line": line}))
        right = play(branches.fork(shared, branch_id="right"), ("wait", {"line": line}))
        compare = branches.compare(left, right)
        self.assertIsNone(compare["first_difference"]["line"])
        self.assertEqual(compare["same_words_different_state"],
                         [{"left": left["current_event_id"], "right": right["current_event_id"]}])

    def test_atomic_save_reopen_quarantine_and_isolate_bad_record(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            a, b = branches.demonstration_pair(channel=True)
            session = {"active": "right", "branches": {"left": a, "right": b}}
            branches.save_session("pair.json", session, root=root)
            self.assertEqual(branches.load_session(root / "pair.json", root=root), session)
            self.assertEqual(branches.load("pair.json", root=root), b)
            self.assertEqual(os.stat(root / "pair.json").st_mode & 0o777, 0o600)
            branches.save("broken.json", a, root=root)
            original = (root / "pair.json").read_bytes()
            with patch.object(branches.os, "replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    branches.save("pair.json", a, root=root)
            self.assertEqual((root / "pair.json").read_bytes(), original)
            self.assertEqual({path.name for path in root.iterdir()}, {"pair.json", "broken.json"})
            corruption = b'{"active":'
            (root / "broken.json").write_bytes(corruption)
            with self.assertRaises(branches.BranchError):
                branches.load("broken.json", root=root, quarantine=True)
            quarantined = list(root.glob("pf5-corrupt-*.json"))
            self.assertEqual([p.read_bytes() for p in quarantined], [corruption])
            self.assertFalse((root / "broken.json").exists())
            self.assertEqual(branches.load_session("pair.json", root=root), session)

    def test_replay_rejects_rehashed_tampering_and_future_link(self):
        a, _ = branches.demonstration_pair(channel=True)
        forged = deepcopy(a)
        receipt = by_action(forged, "check_delivery")
        receipt["cause_refs"] = [forged["events"][-1]["id"]]
        receipt["record_hash"] = world.digest({key: value for key, value in receipt.items() if key != "record_hash"})
        forged["content_hash"] = world._state_hash(forged)
        with self.assertRaises(branches.BranchError):
            branches.verify(forged)
        for key in ("world_hash", "prefix_hash", "content_hash"):
            altered = deepcopy(a)
            altered[key] = "0" * 64
            with self.subTest(key=key), self.assertRaises(branches.BranchError):
                branches.verify(altered)
        with TemporaryDirectory() as temp:
            record = {"active": "main", "branches": {"main": forged}}
            dest = Path(temp) / "forged.json"
            dest.write_bytes(world.canonical({"schema": branches.SAVE_SCHEMA, "session": record,
                                               "checksum": world.digest([branches.SAVE_SCHEMA, record])}))
            with self.assertRaises(branches.BranchError):
                branches.load(dest, root=temp)

    def test_saved_path_does_not_follow_links_or_escape_the_root(self):
        with TemporaryDirectory() as temp, TemporaryDirectory() as outside:
            root = Path(temp)
            foreign = Path(outside) / "foreign.json"
            foreign.write_bytes(b"untouched")
            (root / "linked").symlink_to(outside, target_is_directory=True)
            (root / "pin.json").symlink_to(foreign)
            state = world.initial_state()
            for path in ("pin.json", "linked/foreign.json", "../elsewhere.json", foreign):
                with self.subTest(path=path):
                    with self.assertRaises((branches.BranchError, OSError)):
                        branches.save(path, state, root=root)
                    with self.assertRaises((branches.BranchError, OSError)):
                        branches.load(path, root=root)
            self.assertEqual(foreign.read_bytes(), b"untouched")
            self.assertTrue((root / "pin.json").is_symlink())

    def test_sealed_text_round_trips_only_in_its_active_branch(self):
        base = play(at_question("S05"), "question_b", ("write_letter", {"text": "МАЯК"}), "seal_letter")
        variant = branches.fork(base, branch_id="try-again")
        self.assertIsNone(world.read_private_letter(variant, "client"))
        self.assertEqual(base["events"], variant["events"])
        self.assertNotIn("МАЯК", json.dumps(variant, ensure_ascii=False))
        self.assertIsNone(world.read_private_letter(branches.replay(base, by_action(base, "write_letter")["id"]), "client"))
        bad = deepcopy(variant)
        bad["private"] = {"letter": {"text": "МАЯК", "branch_id": variant["branch_id"]}}
        with self.assertRaises(branches.BranchError):
            branches.verify(bad)
        with TemporaryDirectory() as temp:
            branches.save("letter.json", base, root=temp)
            opened = branches.load("letter.json", root=temp)
            self.assertEqual(world.read_private_letter(opened, "client"), "МАЯК")
            deleted = world.reduce(opened, "delete_letter")
            branches.save("letter.json", deleted, root=temp)
            self.assertNotIn("МАЯК", (Path(temp) / "letter.json").read_text(encoding="utf-8"))

    def test_custom_cast_order_is_stable_across_reopen(self):
        state = play(world.initial_state(), "begin", "note_lateness", "offer_figures", "agree_figures",
                     ("nominate", {"roles": ["waiting", "self"], "figure_ids": {"self": "f3", "waiting": "f1"}}))
        with TemporaryDirectory() as temp:
            branches.save("cast.json", state, root=temp)
            reopened = branches.load("cast.json", root=temp)
            self.assertEqual(world.available_actions(state), world.available_actions(reopened))
            self.assertEqual(world.reduce(state, "accept_role"), world.reduce(reopened, "accept_role"))

    def test_fifty_offline_control_pairs(self):
        for i in range(50):
            channel = i % 2 == 0
            seed = 51002 if i == 2 else i
            with self.subTest(seed=seed, channel=channel):
                base = at_question(seed=seed, channel=channel)
                routes = []
                order = ("B", "A") if i % 2 else ("A", "B")
                for condition in order:
                    state = branches.fork(base, branch_id=condition)
                    route = ["question_" + condition.lower()]
                    if i % 7 == 0:
                        route += ["pause", "advance_world", "contact", "check_delivery", "advance_world", "skip_return"]
                    else:
                        route += ["hold", "keep_placement", "close_meeting", "advance_world", "contact",
                                  "check_delivery", "advance_world", "enter_return"]
                        route += ["permit_memory", "recall", "end_return"] if i % 3 else ["decline_memory", "end_return"]
                    state = play(state, *route)
                    self.assertTrue(branches.verify(state))
                    routes.append(state)
                a, b = routes
                self.assertEqual(a["world_hash"], b["world_hash"])
                self.assertEqual(a["prefix_hash"], b["prefix_hash"])
                self.assertEqual(a["facts"], b["facts"])
                self.assertEqual(a["objects"], b["objects"])
                self.assertEqual(a["facts"]["request_received"], channel)
                self.assertEqual(a["objects"]["receipt"]["status"] == "received", channel)
                self.assertFalse(a["facts"]["time_confirmed"])
                self.assertEqual([e.get("quote") for e in a["events"] if e["type"] == "recall"],
                                 [e.get("quote") for e in b["events"] if e["type"] == "recall"])
                if i % 7 == 0 or i % 3 == 0:
                    self.assertFalse(any("quote" in e for e in a["events"]))


if __name__ == "__main__":
    unittest.main()
