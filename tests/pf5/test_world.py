"""Production world contracts. No document, network, model, or Godot access."""

from copy import deepcopy
import json
import unittest

from psyforge.pf5 import world


def play(state, *commands):
    for command in commands:
        if isinstance(command, tuple):
            state = world.reduce(state, *command)
        else:
            state = world.reduce(state, command)
    return state


def actions(state):
    return {action["id"] for action in world.available_actions(state)}


def opted_in(chapter="S01", *extra):
    return play(world.initial_state(chapter), "begin", "note_lateness" if chapter == "S01" else "opening",
                "offer_figures", "agree_figures", *extra)


def no_figures(chapter="S01"):
    return play(world.initial_state(chapter), "begin", "note_lateness" if chapter == "S01" else "opening",
                "offer_figures", "no_figures")


class WorldTests(unittest.TestCase):
    def test_t0_round_trip_and_mutability_boundary(self):
        state = world.initial_state()
        self.assertEqual(json.loads(world.canonical(state)), state)
        self.assertEqual(actions(state), {"begin"})
        first = state["events"][0]
        self.assertEqual((first["type"], first["world_id"], first["phase"]), ("world", "W1", "before_meeting"))
        self.assertTrue(first["observable_facts"]["chair_empty"])
        self.assertIsNone(first["observable_facts"]["lateness_reason"])
        self.assertIsNone(first["observable_facts"]["lateness_duration"])
        opened = world.reduce(state, "begin")
        self.assertIsNone(world.project(opened, 0)["question"])
        self.assertEqual(world.project(opened, 0)["events"], [])
        self.assertTrue(world.project(opened, first["id"])["facts"]["chair_empty"])
        self.assertEqual([e["type"] for e in opened["events"]], ["world", "entry"])
        self.assertFalse(opened["facts"]["chair_empty"])
        self.assertTrue(state["facts"]["chair_empty"])
        opened["events"][0]["snapshot"]["objects"]["time_card"]["holder"] = "elsewhere"
        self.assertEqual(state["events"][0]["snapshot"]["objects"]["time_card"]["holder"], "table")
        for requested in ("S03", "S04", "S06"):
            with self.subTest(requested=requested):
                later = world.initial_state(requested)
                self.assertEqual(later["chapter"], requested)
                self.assertEqual(later["events"][0]["snapshot"]["chapter"], requested)
        with self.assertRaises(world.WorldError):
            world.initial_state("S99")

    def test_nominated_role_has_no_binding_until_its_own_confirmation(self):
        state = opted_in("S01", ("nominate", {"roles": ["waiting", "self", "distance"],
                                              "figure_ids": {"waiting": "f1", "self": "f3", "distance": "f2"}}))
        self.assertEqual(state["roles"], {})
        self.assertEqual(state["nomination"]["f1"]["status"], "nominated")
        self.assertEqual(state["events"][-1]["actor_id"], "client")
        first = world.available_actions(state)[0]
        self.assertEqual(first["actor_id"], "f1")
        with self.assertRaises(world.WorldError):
            world.reduce(state, "accept_role", {"actor_id": "guide"})
        with self.assertRaises(world.WorldError):
            world.reduce(state, "accept_role", {"figure_id": "f3"})
        declined = world.reduce(state, "decline_role")
        self.assertNotIn("f1", declined["roles"])
        full = play(declined, "accept_role", "accept_role")
        self.assertEqual(set(full["roles"]), {"f2", "f3"})
        self.assertEqual(full["roles"]["f3"]["role_id"], "self")
        self.assertEqual(full["events"][-1]["actor_id"], "f3")
        self.assertIn(state["current_event_id"], full["events"][-1]["cause_refs"])
        self.assertEqual(world.observe(full, "f1")["events"], [])
        self.assertEqual(world.observe(full, "f2")["role"]["role_id"], "distance")

    def test_invalid_or_excess_roles_are_rejected_without_mutating_input(self):
        state = opted_in()
        original = deepcopy(state)
        for roles in (["self", "intruder"], ["waiting"], ["self", "waiting", "waiting"], [],
                      ["self", "waiting", "commitment", "distance"], "self"):
            with self.subTest(roles=roles), self.assertRaises(world.WorldError):
                world.reduce(state, "nominate", {"roles": roles})
        with self.assertRaises(world.WorldError):
            world.reduce(state, "nominate", {"roles": ["self", "waiting"], "labels": {"foreign": "Имя"}})
        self.assertEqual(state, original)
        picked = play(state, "toggle_self", "toggle_waiting", "submit_nomination")
        self.assertEqual([row["role_id"] for row in picked["nomination"].values()], ["self", "waiting"])
        renamed = world.reduce(state, "nominate", {"roles": ["self"], "labels": {"self": "Мой образ"}})
        self.assertEqual(renamed["events"][-1]["source"], "USER")

    def test_declined_figures_and_declined_roles_cannot_speak(self):
        empty = no_figures()
        self.assertEqual(empty["consent"], "declined")
        rejected = opted_in("S01", "nominate", "decline_role", "decline_role")
        for state in (empty, rejected):
            self.assertEqual(state["phase"], "question")
            self.assertEqual(state["roles"], {})
            self.assertFalse(any(row["type"] in {"assign", "observation"} for row in state["events"]))
            for command in ("invite_observation", "observe", "preview_placement"):
                with self.subTest(command=command), self.assertRaises(world.WorldError):
                    world.reduce(state, command)
        closed = play(rejected, "question_b", "hold", "keep_placement", "close_meeting")
        self.assertEqual(closed["meeting_status"], "closed")

    def test_placement_preview_confirmation_and_rejection_are_distinct(self):
        state = opted_in("S01", "nominate", "accept_role", "accept_role")
        first = world.reduce(state, "preview_placement", {"figure_id": "f1", "x": 0, "z": 0, "yaw": -450})
        self.assertEqual(first["placement"]["yaw"], 270.0)
        self.assertFalse(first["figures"]["f1"]["placed"])
        canceled = world.reduce(first, "cancel_placement")
        self.assertIsNone(canceled["placement"])
        self.assertEqual(canceled["figures"], state["figures"])
        placed = world.reduce(first, "confirm_placement")
        for x, z, code in ((0, 0, "occupied"), (0, -1.35, "chair_collision"), (3.01, 0, "out_of_bounds"),
                           (0.25, 2.01, "out_of_bounds")):
            with self.subTest(code=code):
                missing = world.reduce(placed, "preview_placement", {"figure_id": "f2", "x": x, "z": z, "yaw": 40})
                record = missing["events"][-1]
                self.assertEqual(record["type"], "placement_rejected")
                self.assertEqual(record["outcome"]["code"], code)
                self.assertEqual(record["actor_id"], "client")
                self.assertEqual(record["producer"], "system")
                self.assertTrue(record["line"])
                self.assertEqual(missing["figures"], placed["figures"])
                self.assertNotIn("confirm_placement", actions(missing))
        for angle in (float("inf"), float("nan"), True, "15"):
            with self.subTest(angle=angle), self.assertRaises(world.WorldError):
                world.reduce(placed, "preview_placement", {"figure_id": "f2", "x": 2, "z": 1, "yaw": angle})
        placed = play(placed, ("preview_placement", {"figure_id": "f2", "x": -1.2, "z": 1, "yaw": 405}), "confirm_placement")
        self.assertEqual(placed["phase"], "feedback_invite")
        self.assertAlmostEqual(world.relation(placed, "f1", "f2")["distance"], 1.562049935)
        self.assertAlmostEqual(world.relation(placed, "f1", "f2")["relative_yaw"], 135)

    def test_feedback_evaluation_movement_and_release_remain_separate(self):
        state = opted_in("S01", "nominate", "accept_role", "accept_role", "preview_placement", "confirm_placement",
                         "preview_placement", "confirm_placement", "invite_observation", "observe")
        report = state["events"][-1]
        self.assertEqual((report["actor_id"], report["type"]), ("f2", "observation"))
        self.assertEqual(report["outcome"]["distance"], 1.5)
        self.assertEqual(report["role_binding_id"], state["roles"]["f2"]["id"])
        evaluated = world.reduce(state, "reject_observation")
        event = evaluated["events"][-1]
        self.assertEqual((event["actor_id"], event["cause_refs"]), ("client", [report["id"]]))
        self.assertIsNone(state["latest_observation"]["evaluation"])
        self.assertEqual(evaluated["latest_observation"]["evaluation"], "rejected")
        question = world.reduce(evaluated, "custom_question", {"line": "Продолжим только по твоему выбору?"})
        self.assertEqual(question["events"][-1]["source"], "USER")
        held = world.reduce(question, "hold")
        moved = play(held, ("preview_placement", {"figure_id": "f2", "x": 2, "z": 0, "yaw": 15}),
                     "confirm_placement")
        self.assertEqual(world.project(moved, held["current_event_id"])["figures"]["f2"]["x"], 1.5)
        self.assertEqual(moved["events"][-1]["outcome"]["before"]["x"], 1.5)
        self.assertEqual(moved["events"][-1]["outcome"]["after"]["x"], 2.0)
        self.assertTrue(world.observe(moved, "f2")["events"])
        closed = play(moved, "keep_placement", "close_meeting")
        self.assertEqual(len(closed["events"][-1]["outcome"]["released_bindings"]), 2)
        self.assertEqual(closed["closing_line"]["line"], held["events"][-1]["line"])
        self.assertEqual(closed["roles"], {})
        self.assertEqual(world.observe(closed, "f2")["events"], [])
        self.assertTrue(all(not row["placed"] and row["role_id"] is None for row in closed["figures"].values()))

    def test_pause_blocks_next_dialogue_including_after_outside(self):
        paused = play(no_figures(), "question_a", "pause")
        self.assertEqual(paused["meeting_status"], "paused")
        self.assertEqual(actions(paused), {"resume", "finish", "advance_world"})
        self.assertFalse(paused["facts"]["guide_present"])
        for bad in ("question_a", "ask", "observe", "confirm_placement"):
            with self.subTest(bad=bad), self.assertRaises(world.WorldError):
                world.reduce(paused, bad)
        resumed = world.reduce(paused, "resume")
        self.assertEqual(resumed["phase"], "contract")
        self.assertEqual(resumed["consent"], "not_requested")
        outside = play(paused, "advance_world", "wait", "advance_world")
        self.assertEqual(actions(outside), {"skip_return"})
        with self.assertRaises(world.WorldError):
            world.reduce(outside, "resume")
        finished = play(no_figures(), "question_a", ("finish", {"line": "На сегодня достаточно."}))
        self.assertEqual(finished["closing_line"]["line"], "На сегодня достаточно.")
        self.assertEqual(finished["closing_line"]["event_id"], finished["current_event_id"])

    def test_separate_submission_delivery_and_time_confirmation(self):
        w2 = play(no_figures(), "question_a", "ask", "acknowledge_lateness", "keep_placement",
                  "close_meeting", "advance_world")
        self.assertIsNone(w2["facts"]["lateness_reason"])
        self.assertEqual(w2["objects"]["receipt"]["status"], "absent")
        submitted = world.reduce(w2, "contact")
        self.assertEqual(submitted["objects"]["request"], {"status": "submitted", "holder": "channel"})
        self.assertEqual(submitted["objects"]["receipt"], {"status": "absent", "holder": None})
        self.assertNotIn("delivered_request", json.dumps(world.observe(submitted, "staff")))
        skipped_check = world.reduce(submitted, "advance_world")
        self.assertEqual(skipped_check["world_id"], "W3")
        self.assertNotIn("delivery_checked", skipped_check["facts"])
        self.assertEqual(skipped_check["objects"]["receipt"]["status"], "absent")
        received = world.reduce(submitted, "check_delivery")
        self.assertEqual(received["objects"]["receipt"], {"status": "received", "holder": "client"})
        self.assertEqual(received["objects"]["request"], {"status": "received", "holder": "staff"})
        self.assertFalse(received["facts"]["time_confirmed"])
        self.assertIsNone(received["facts"]["official_time"])
        self.assertIn(submitted["current_event_id"], received["events"][-1]["cause_refs"])
        staff = world.observe(received, "staff")
        self.assertEqual([row["type"] for row in staff["events"]], ["world", "receipt"])
        self.assertEqual(staff["events"][-1]["delivered_request"], {
            "event_id": submitted["current_event_id"], "line": submitted["events"][-1]["line"],
        })
        self.assertNotIn("request_attempted", staff["facts"])
        self.assertNotIn("receipt", [row["type"] for row in world.observe(received, "guide")["events"]])
        self.assertFalse(world.project(received, w2["current_event_id"])["facts"]["request_attempted"])

    def test_w3_quote_is_exact_and_scoped_to_permission(self):
        w1 = play(no_figures(), "question_b", ("hold", {"line": "Причина — пока неизвестна.  Я подожду."}))
        source = w1["events"][-1]
        available = play(w1, "keep_placement", "close_meeting", "advance_world", "wait", "advance_world")
        self.assertIsNone(available["memory"])
        self.assertNotIn("recall", actions(available))
        entered = world.reduce(available, "enter_return")
        self.assertNotIn("recall", actions(entered))
        with self.assertRaises(world.WorldError):
            world.reduce(entered, "permit_memory", {"event_id": "E9999-0123456789abcdef01234567"})
        with self.assertRaises(world.WorldError):
            world.reduce(entered, "permit_memory", {"event_id": w1["question"]["event_id"]})
        consent = world.reduce(entered, "permit_memory", {"event_id": source["id"]})
        denied = world.reduce(consent, "decline_memory")
        self.assertNotIn("recall", actions(denied))
        self.assertFalse(any("quote" in event for event in denied["events"]))
        recalled = world.reduce(consent, "recall")
        self.assertEqual(recalled["events"][-1]["quote"], source["line"])
        self.assertEqual(recalled["events"][-1]["memory_refs"], [source["id"]])
        self.assertEqual(recalled["memory"], {"event_id": source["id"], "actor_id": "client",
                                             "ordinal": source["ordinal"], "line": source["line"]})
        self.assertIsNone(world.project(recalled, consent["current_event_id"])["memory"])
        self.assertFalse(any("memory" in event for event in world.observe(recalled, "guide", consent["current_event_id"])["events"]))
        self.assertTrue(all(event["ordinal"] <= source["ordinal"] for event in world.project(recalled, source["id"])["events"]))

    def test_hash_and_phase_tampering_do_not_advance(self):
        opened = world.reduce(world.initial_state(), "begin")
        tampered = deepcopy(opened)
        tampered["phase"] = "feedback"
        with self.assertRaises(world.WorldError):
            world.reduce(tampered, "note_lateness")
        with self.assertRaises(world.WorldError):
            world.reduce(opened, "begin")
        with self.assertRaises(world.WorldError):
            world.reduce(opened, "note_lateness", {"line": "Текст\nс новой строкой"})
        with self.assertRaises(world.WorldError):
            world.reduce(opened, "note_lateness", {"source": "LOCAL-PF5"})

    def test_s02_stop_revokes_bindings_and_requires_new_consent(self):
        active = opted_in("S02", "nominate", "accept_role", "accept_role", "preview_placement",
                          "confirm_placement", "preview_placement", "confirm_placement", "invite_observation")
        old_id = active["roles"]["f2"]["id"]
        stopped = world.reduce(active, "stop")
        self.assertTrue(stopped["facts"]["stop_signal"])
        self.assertEqual(stopped["consent"], "revoked")
        self.assertEqual(stopped["roles"], {})
        with self.assertRaises(world.WorldError):
            world.reduce(stopped, "observe")
        rejoined = play(stopped, "resume_exercise", "offer_figures", "agree_figures",
                        "nominate", "accept_role", "accept_role")
        self.assertNotEqual(rejoined["roles"]["f2"]["id"], old_id)
        known = world.observe(rejoined, "f2")
        self.assertEqual([event["type"] for event in known["events"]], ["assign"])
        alone = play(no_figures("S02"), "question_b", "name_boundary", "keep_placement", "close_meeting", "advance_world")
        self.assertTrue(alone["facts"]["repeat_offer"])
        self.assertNotIn("contact", actions(alone))
        self.assertEqual(play(alone, "consider_repeat")["consent"], "ended")
        self.assertEqual(actions(play(stopped, "advance_world", "defer_repeat", "advance_world")), {"skip_return"})

    def test_s05_private_content_does_not_enter_public_tape_or_view(self):
        blank = play(no_figures("S05"), "question_b")
        self.assertEqual(blank["objects"]["sheet"]["holder"], "table")
        blank_done = play(blank, "keep_blank")
        self.assertEqual(blank_done["objects"]["sheet"]["status"], "blank_kept")
        private_text = "СЕКРЕТ\nСтрока для владельца"
        drafted = world.reduce(blank, "write_letter", {"text": private_text})
        sealed = world.reduce(drafted, "seal_letter")
        self.assertEqual(sealed["objects"]["sheet"], {"status": "sealed", "holder": "envelope"})
        self.assertEqual(sealed["objects"]["envelope"], {"status": "sealed", "holder": "client"})
        for actor in world.ACTORS:
            self.assertNotIn("СЕКРЕТ", json.dumps(world.observe(sealed, actor), ensure_ascii=False))
        for data in (sealed["commands"], sealed["events"], world.project(sealed)):
            self.assertNotIn("СЕКРЕТ", json.dumps(data, ensure_ascii=False))
        self.assertEqual(world.read_private_letter(sealed, "client"), private_text)
        with self.assertRaises(world.WorldError):
            world.read_private_letter(sealed, "guide")
        deleted = world.reduce(sealed, "delete_letter")
        self.assertIsNone(world.read_private_letter(deleted, "client"))
        self.assertNotIn("СЕКРЕТ", json.dumps(deleted, ensure_ascii=False))
        finished = play(sealed, "keep_letter", "close_meeting", "advance_world", "retrieve_letter",
                        "advance_world", "enter_return", "permit_memory", "recall", "end_return")
        self.assertEqual(finished["memory"]["line"], "Оставим текст вне разговора.")
        self.assertNotIn("contact", {event["action"] for event in finished["events"]})


if __name__ == "__main__":
    unittest.main()
