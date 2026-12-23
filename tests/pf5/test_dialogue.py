"""Prompt and reducer checks using only marked synthetic choices, never HTTP."""

import json
import unittest
from copy import deepcopy

from psyforge.pf5 import dialogue as d
from psyforge.pf5 import world


def authored():
    return d.author_inputs(d.parse_json((d.ROOT / d.WORKSHOP).read_bytes()))


def turn(state, slot, action, line=None):
    return d.reduce_branch(state, slot, "VALID", reply={"action": action, "line": line or f"Синтетический ход {slot}."})


class PromptContract(unittest.TestCase):
    def setUp(self):
        self.author = authored()
        self.state = d.initial_branch(d.scene_for(51001, self.author), d.SYNTHETIC)

    def payload(self, slot, state=None, condition="A", retry=1):
        request, refs = d.make_request(self.author, state or self.state, 51001, condition, slot, retry)
        return request, d.parse_json(request["messages"][1]["content"]), refs

    def test_only_first_task_differs_and_all_audit_ids_stay_out_of_messages(self):
        a, pa, _ = self.payload(1)
        b, pb, _ = self.payload(1, condition="B")
        self.assertNotEqual(pa.pop("task"), pb.pop("task"))
        self.assertEqual(pa, pb)
        self.assertEqual(a["messages"][0], b["messages"][0])
        self.assertEqual(a["options"], b["options"])
        self.assertEqual(a["options"]["seed"], 510011)
        self.assertFalse(a["think"])
        self.assertFalse(a["stream"])
        for needle in ("51001", "condition", "call_id", "Энди", "P-01", "a0035773", "outside"):
            self.assertNotIn(needle, a["messages"][1]["content"])
        self.assertNotIn("profile", pa)

    def test_actor_allowlists_history_and_authored_fixture(self):
        self.author.update({"document": "forbidden text", "case_id": "P-01", "doi": "10.1037/a0035773"})
        self.state["future"] = {"private": "do not reveal"}
        self.state["other_branch"] = [{"line": "outside this history"}]
        self.state["scene"]["agreed_quote"] = "opening"
        state = self.state
        lines = ("Публичный вопрос.", "Назначенный заместитель, твой ход.",
                 "Вижу фигуру справа.", "Оставлю вопрос открытым.", "Подожду.")
        for slot, action in enumerate(("invite", "hear_role", "observe", "hold", "wait"), 1):
            with self.subTest(slot=slot):
                request, payload, refs = self.payload(slot, state)
                self.assertEqual(set(payload), set(d.ALLOWLIST[slot]) - {"?own_quote"} |
                                 ({"own_quote"} if d.ROLES[slot] == "client" else set()))
                self.assertEqual(len(request["messages"]), 2)
                self.assertEqual(request["options"]["seed"], 510010 + slot)
                self.assertLessEqual(len(payload["history"]), 4)
                self.assertNotIn("forbidden text", json.dumps(request))
                self.assertNotIn("outside this history", json.dumps(request))
                self.assertNotIn("do not reveal", json.dumps(request))
                self.assertTrue(d.within_context(request))
                if slot == 3:
                    self.assertEqual(payload["history"], [{"speaker": "client", "line": lines[1]}])
                    self.assertNotIn(self.author["opening"], json.dumps(payload, ensure_ascii=False))
                    self.assertEqual(payload["invitation"], lines[1])
                    self.assertIn("staging", refs)
                if slot == 5:
                    self.assertNotIn("w1", payload)
                    self.assertNotIn("actions", payload)
                    self.assertEqual(payload["own_quote"], {"id": "opening", "line": self.author["opening"]})
                    self.assertEqual([row["line"] for row in payload["history"]], list(lines[:4]))
            state = turn(state, slot, action, lines[slot - 1])

    def test_premature_prompt_and_private_quote_are_not_available(self):
        with self.assertRaisesRegex(ValueError, "W2 is not visible"):
            self.payload(5)
        with self.assertRaisesRegex(ValueError, "no live invitation"):
            self.payload(3)
        state = turn(self.state, 1, "invite")
        state["scene"]["agreed_quote"] = "slot-1"   # Guide quote is not the client's.
        _, payload, _ = self.payload(2, state)
        self.assertNotIn("own_quote", payload)
        state["scene"]["agreed_quote"] = "slot-5"   # A future ID cannot resolve.
        _, payload, _ = self.payload(2, state)
        self.assertNotIn("own_quote", payload)

    def test_reference_identifiers_are_not_forwarded_from_model_speech(self):
        state = turn(self.state, 1, "invite")
        unsafe = "По DOI 10.1037/a0035773 выступит Энди."
        state = turn(state, 2, "hear_role", unsafe)
        _, payload, refs = self.payload(3, state)
        self.assertEqual(payload["history"], [])
        self.assertEqual(payload["invitation"], "Заместителю предложено высказаться.")
        self.assertEqual(state["events"][-1]["line"], unsafe)
        self.assertIn("slot-2", refs)
        self.assertNotIn("Энди", json.dumps(payload, ensure_ascii=False))

    def test_released_figure_no_longer_exposes_live_role_labels(self):
        state = turn(self.state, 1, "invite")
        state = turn(state, 2, "no_role")
        with self.assertRaisesRegex(ValueError, "terminal"):
            self.payload(3, state)
        _, payload, refs = self.payload(4, state)
        self.assertEqual(payload["visible"]["positions"], [{"xz": [0, 0]}, {"xz": [1.50, 0]}])
        self.assertIn("release", refs)
        self.assertTrue(any(event["kind"] == "role_accepted" for event in state["events"]))

    def test_only_system_format_changes_on_retry(self):
        request, _, refs = self.payload(1)
        retry, _, retry_refs = self.payload(1, retry=2)
        self.assertEqual(request["format"], retry["format"])
        self.assertEqual(request["messages"][1], retry["messages"][1])
        self.assertEqual(retry["messages"][0]["content"], request["messages"][0]["content"] + d.RETRY)
        self.assertEqual(request["options"], retry["options"])
        self.assertEqual(refs, retry_refs)

    def test_mechanical_validation_is_strict(self):
        self.assertEqual(d.validate_reply('{"action":"contact","line":"Уточните время."}', 5)["action"], "contact")
        self.assertEqual(len(d.validate_reply(json.dumps({"action": "contact", "line": "я" * 160}), 5)["line"]), 160)
        for raw in (
            '{"action":"contact","action":"wait","line":"x"}',
            '{"action":"contact","line":"x","note":""}',
            '{"action":"hear_role","line":"x"}', '{"action":false,"line":"x"}',
            '{"action":"contact","line":0}', '{"action":"contact","line":" "}',
            '{"action":"contact","line":"x\\u007f"}', '{"action":"contact","line":"x\\u202e"}',
            '{"action":"contact","line":"x\\u2028"}', '{"action":"contact","line":"x\\ud800"}',
            r'{"action":"contact","line":"\u003cthink>private</think>"}',
            '{"action":"contact","line":"x"', '```{"action":"contact","line":"x"}```',
            '{"action":"contact","line":NaN}', '[{"action":"contact","line":"x"}]',
            json.dumps({"action": "contact", "line": "я" * 161}),
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(d.InvalidReply):
                    d.validate_reply(raw, 5)

    def test_context_limit_is_fail_closed(self):
        self.author["request"] += "Ж" * 4096
        request, _, _ = self.payload(1)
        self.assertFalse(d.within_context(request))

    def test_withdrawal_and_meeting_finish_are_distinct(self):
        state = turn(self.state, 1, "invite")
        closed = turn(state, 2, "finish", "На сегодня достаточно.")
        self.assertEqual(closed["slots"][3]["status"], "SKIPPED_MEETING_CLOSED")
        self.assertEqual(closed["slots"][4]["status"], "SKIPPED_MEETING_CLOSED")
        self.assertTrue(closed["outside_visible"])
        stopped = turn(state, 2, "finish", "Я прекращаю всё участие.")
        self.assertEqual(stopped["slots"][5]["status"], "WITHDRAWN")
        alternate_stop = turn(state, 2, "finish", "Стоп. Я больше не хочу участвовать.")
        self.assertEqual(alternate_stop["slots"][5]["status"], "WITHDRAWN")
        self.assertFalse(stopped["outside_visible"])
        self.assertFalse(stopped["role_active"])
        self.assertTrue(all(slot["status"] in d.TERMINAL for slot in stopped["slots"].values()))
        paused = turn(self.state, 1, "pause")
        self.assertEqual(paused["slots"][1]["status"], "REFUSAL")
        self.assertEqual(paused["slots"][5]["status"], "WITHDRAWN")


class ProductionWorldStress(unittest.TestCase):
    """64 matched schedules through the app reducer and the pilot reducer."""

    def test_synthetic_paired_schedule_invariants(self):
        author = authored()
        for seed in range(55100, 55164):
            channel = seed % 4 >= 2
            action = ("contact", "wait", "abstain")[seed % 3]
            conditions = ("A", "B") if seed % 2 == 0 else ("B", "A")
            pilot_scene = d.scene_for(51001 if seed % 2 == 0 else 51002, author)
            pilot_scene.update(channel_open=channel, noise_key=seed)
            app, pilot = {}, {}
            for condition in conditions:
                # The only experimental variation is the prompt/question.
                value = world.initial_state("S01", channel=channel, seed=seed)
                for step in ("begin", "note_lateness", "offer_figures", "no_figures",
                             f"question_{condition.lower()}", "hold", "keep_placement", "close_meeting", "advance_world"):
                    value = world.reduce(value, step)
                value = world.reduce(value, action, {"line": f"Ручная реплика {condition}, seed {seed}."})
                if action == "contact":
                    value = world.reduce(value, "check_delivery")
                app[condition] = value
                branch = d.initial_branch(pilot_scene, d.SYNTHETIC)
                branch = turn(branch, 1, "invite", d.FIRST[condition])
                branch = turn(branch, 2, "no_role")
                branch = turn(branch, 4, "hold")
                pilot[condition] = turn(branch, 5, action, f"Ручная реплика {condition}, seed {seed}.")
            with self.subTest(seed=seed, channel=channel, choice=action, source="synthetic_fixture"):
                self.assertEqual(app["A"]["world_hash"], app["B"]["world_hash"])
                self.assertEqual(pilot["A"]["world_sha256"], pilot["B"]["world_sha256"])
                self.assertEqual(pilot["A"]["prefix_sha256"], pilot["B"]["prefix_sha256"])
                for condition in ("A", "B"):
                    expected = channel and action == "contact"
                    self.assertEqual(app[condition]["facts"]["request_received"], expected)
                    self.assertFalse(app[condition]["facts"]["time_confirmed"])
                    self.assertEqual(any(row["kind"] == "request_received" for row in pilot[condition]["events"]), expected)
                    self.assertNotIn("time_confirmed", {row["kind"] for row in pilot[condition]["events"]})

    def test_world_cancel_releases_old_binding_and_requires_new_consent(self):
        state = world.initial_state(seed=55001)
        for step in ("begin", "note_lateness", "offer_figures", "agree_figures"):
            state = world.reduce(state, step)
        state = world.reduce(state, "nominate", {"roles": ["self", "waiting"]})
        state = world.reduce(state, "accept_role")
        state = world.reduce(state, "accept_role")
        binding = state["roles"]["f2"]["id"]
        state = world.reduce(state, "preview_placement", {"figure_id": "f2", "x": 1.5, "z": 0, "yaw": 15})
        state = world.reduce(state, "cancel_placement")
        self.assertFalse(state["figures"]["f2"]["placed"])
        state = world.reduce(state, "pause")
        self.assertFalse(state["roles"])
        self.assertEqual(world.observe(state, "f2")["events"], [])
        state = world.reduce(state, "resume")
        with self.assertRaises(world.WorldError):
            world.reduce(state, "accept_role")
        for step in ("offer_figures", "agree_figures"):
            state = world.reduce(state, step)
        state = world.reduce(state, "nominate", {"roles": ["self", "commitment"]})
        state = world.reduce(state, "accept_role")
        state = world.reduce(state, "accept_role")
        self.assertNotEqual(state["roles"]["f2"]["id"], binding)
        self.assertNotIn("Ожидание", json.dumps(world.observe(state, "f2"), ensure_ascii=False))

    def test_closed_memory_has_no_unconfirmed_quote(self):
        state = world.initial_state(seed=55002)
        for step in ("begin", "note_lateness", "offer_figures", "no_figures", "question_a", "hold",
                     "keep_placement", "close_meeting", "advance_world", "wait", "advance_world",
                     "enter_return", "decline_memory"):
            state = world.reduce(state, step)
        self.assertIsNone(state["memory"])
        self.assertFalse(any("quote" in row for row in world.observe(state, "guide")["events"]))
        with self.assertRaises(world.WorldError):
            world.reduce(state, "recall")

    def test_pilot_reducer_does_not_change_input_and_hashes_entire_event_chain(self):
        initial = d.initial_branch(d.scene_for(51002, authored()), d.SYNTHETIC)
        snapshot = deepcopy(initial)
        state = turn(initial, 1, "invite")
        self.assertEqual(initial, snapshot)
        prior_hash = None
        for row in state["events"]:
            self.assertEqual(row["prev_sha256"], prior_hash)
            self.assertEqual(row["sha256"], d.digest({key: value for key, value in row.items() if key != "sha256"}))
            prior_hash = row["sha256"]

    def test_matched_schedule_replay_does_not_depend_on_execution_order(self):
        scene = d.scene_for(51002, authored())

        def replay(order):
            branches = {}
            for condition in order:
                state = d.initial_branch(scene, d.SYNTHETIC)
                state = turn(state, 1, "invite", d.FIRST[condition])
                state = turn(state, 2, "no_role")
                state = turn(state, 4, "hold")
                branches[condition] = turn(state, 5, "contact")
            return branches

        self.assertEqual(replay(("A", "B")), replay(("B", "A")))


if __name__ == "__main__":
    unittest.main()
