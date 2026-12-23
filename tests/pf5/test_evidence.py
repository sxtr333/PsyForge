"""Temporary PF5 evidence fixtures: no actual HTTP, no archive mutations."""

import json
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from psyforge.pf5 import dialogue as d
from psyforge.pf5 import evidence as e

MODEL_DIGEST = "1" * 64
ACTIONS = {1: "invite", 2: "hear_role", 3: "observe", 4: "hold", 5: "contact"}


def emit(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(d.canonical(value) + b"\n")


def read(path):
    return d.parse_json(path.read_bytes())


def legacy(root, relative, n, *, v11=False, previous_hash=None):
    """Marked, in-memory legacy journal; no captured model outputs used by a test."""
    dest = root / relative
    plan = {"version": "v1.1" if v11 else "local-pilot-v1", "fixture": "SYNTHETIC_TEST"}
    progress = {"reserved": n, "accepted": 0}   # Counting accepted would give 0 instead of 23 + 48.
    rows = [{"call": i, "request_sha": d.digest([relative.as_posix(), i]), "state": "rejected"}
            for i in range(1, n + 1)]
    if v11:
        plan.update(previous=23, cap=72, previous_hash=previous_hash)
        progress.update(previous=23, cap=72)
        for i, row in enumerate(rows, 1):
            emit(dest / f"attempts/{i:03}.json", row)
    else:
        progress["limit"] = 96
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "turns.jsonl").write_bytes(b"".join(d.canonical(row) + b"\n" for row in rows))
    emit(dest / "plan.json", plan)
    emit(dest / "progress.json", progress)
    return e._legacy_digest([progress, rows])


def reply(action, line="Синтетическая реплика.", **metadata):
    return {"model": d.MODEL, "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": d.canonical({"action": action, "line": line}).decode()},
            "prompt_eval_count": 123, "eval_count": 14, **metadata}


class FixtureTransport:
    def __init__(self, out, choose=None, *, model_digest=MODEL_DIGEST):
        self.out, self.choose = out, choose
        self.model_digest = model_digest
        self.tags = 0
        self.calls = []
        self.pre_send_verified = []

    def __call__(self, path, request):
        if path == "/api/tags":
            assert request is None
            self.tags += 1
            return {"models": [{"name": d.MODEL, "model": d.MODEL, "digest": self.model_digest}]}
        assert path == "/api/chat"
        progress = read(self.out / "progress.json")
        n = progress["reserved"]
        record = read(self.out / f"attempts/{n:03}.json")
        reservation = record["reservation"]
        assert reservation["call_id"] == n
        assert progress["chain"][n - 1]["reservation_sha256"] == d.digest(reservation)
        assert reservation["request_sha256"] == d.digest(request)
        assert reservation["plan_sha256"] == read(self.out / "plan.json")["plan_sha256"]
        assert record["result"] is None
        self.pre_send_verified.append(n)
        self.calls.append((reservation, request))
        value = self.choose(reservation) if self.choose else ACTIONS[reservation["slot"]]
        if isinstance(value, BaseException):
            raise value
        return reply(value) if isinstance(value, str) else value


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pf5-synthetic-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root / d.OUT_REL
        author = read(d.ROOT / d.WORKSHOP)
        author["test_fixture"] = "SYNTHETIC_TEST"
        emit(self.root / d.WORKSHOP, author)
        source_hash = legacy(self.root, e.OLD, 23)
        legacy(self.root, e.V11, 48, v11=True, previous_hash=source_hash)

    def run_mock(self, transport=None, **options):
        transport = transport or FixtureTransport(self.out)
        return e.run_pilot(self.out, transport, root=self.root, **options), transport

    def get_attempt(self, number):
        return self.out / f"attempts/{number:03}.json"

    def test_exact_schedule_and_prior_checkpoint_before_every_send(self):
        def choices(call):
            if call["slot"] == 5 and call["condition"] == "B":
                return "wait"
            return ACTIONS[call["slot"]]

        report, mock = self.run_mock(FixtureTransport(self.out, choices))
        self.assertEqual(report["status"], "COMPLETE", report)
        self.assertEqual(report["origin"], d.SYNTHETIC)
        self.assertEqual(report["prior"], 71)
        self.assertEqual(report["cap"], 24)
        self.assertEqual(report["remaining"], 4)
        self.assertEqual(mock.tags, 1)
        self.assertEqual(mock.pre_send_verified, list(range(1, 21)))
        self.assertEqual([(r["seed"], r["condition"], r["slot"]) for r, _ in mock.calls],
                         [(seed, condition, slot) for seed, conditions in d.ORDER
                          for condition in conditions for slot in range(1, 6)])
        self.assertEqual(report["stats"]["delta_pp"], -100.0)
        self.assertEqual(report["stats"]["Q"], 1.0)
        self.assertEqual(report["stats"]["P"], 1.0)
        self.assertEqual(report["stats"]["G"], 1.0)
        self.assertEqual(report["stats"]["sent_requests"], 2)
        for pair in report["pairs"]:
            self.assertEqual(pair["branches"]["A"]["prefix_sha256"], pair["branches"]["B"]["prefix_sha256"])
            self.assertEqual(pair["branches"]["A"]["world_sha256"], pair["branches"]["B"]["world_sha256"])
        for number in range(1, 21):
            row = read(self.get_attempt(number))
            self.assertEqual(row["result_sha256"], d.digest(row["result"]))
            self.assertEqual(row["result"]["service"]["eval_count"], 14)
            self.assertEqual(row["reservation"]["model_digest"], MODEL_DIGEST)
            self.assertTrue(e._time(row["reservation"]["reserved_at"]))
            self.assertTrue(e._time(row["result"]["finished_at"]))
            if number > 1:
                self.assertEqual(row["reservation"]["prior_attempt_sha256"], d.digest(read(self.get_attempt(number - 1))))
        with patch.object(e, "_local_http", side_effect=AssertionError("verification used network")) as network:
            replay = e.verify(self.out, root=self.root)
            rejected = e.verify(self.out, root=self.root, require_local=True)
            network.assert_not_called()
        self.assertTrue(replay["verified"])
        self.assertEqual(replay["pairs"], report["pairs"])
        self.assertFalse(rejected["passed"], "synthetic origin must not meet G5")

    def test_format_retry_is_neutral_global_and_slot_local(self):
        def choices(call):
            if call["attempt"] == 1 and call["slot"] <= 2:
                return reply("unknown action")
            return ACTIONS[call["slot"]]

        report, mock = self.run_mock(FixtureTransport(self.out, choices))
        reserves = [r for r, _ in mock.calls]
        self.assertEqual(sum(r["attempt"] == 2 for r in reserves), 4, report)
        for i, (cur, request) in enumerate(mock.calls):
            if cur["attempt"] == 2:
                prev, req = mock.calls[i - 1]
                self.assertEqual(cur["slot"], prev["slot"])
                self.assertEqual(cur["seed"], prev["seed"])
                self.assertEqual(request["options"]["seed"], req["options"]["seed"])
                self.assertEqual(request["messages"][1], req["messages"][1])
        self.assertEqual(report["status"], "PARTIAL")
        self.assertEqual(report["stats"]["complete_pairs"], 1)
        self.assertEqual(report["stats"]["technical_errors"], 6)
        self.assertTrue(e.verify(self.out, root=self.root)["verified"])

    def test_consumes_at_most_24_new_attempts_and_leaves_global_reserve(self):
        def choices(call):
            if call["slot"] == 2 and call["attempt"] == 1:
                return reply("hear_role", line="")  # Known bad format, followed by one good retry.
            return ACTIONS[call["slot"]]

        report, mock = self.run_mock(FixtureTransport(self.out, choices))
        self.assertEqual(report["status"], "COMPLETE")
        self.assertEqual(report["reserved"], 24)
        self.assertEqual(report["remaining"], 0)
        self.assertEqual(report["line_remaining"], 1)
        self.assertEqual(report["stats"]["Q"], 20 / 24)
        self.assertEqual(report["stats"]["P"], 1.0)
        self.assertEqual(len(mock.calls), 24)
        replay, second = self.run_mock()
        self.assertEqual(replay["reserved"], 24)
        self.assertEqual((second.tags, second.calls), (0, []))

    def test_no_role_decline_and_withdrawal_are_not_technical_errors(self):
        def choices(call):
            seed, condition, slot = (call[key] for key in ("seed", "condition", "slot"))
            if seed == 51001 and slot == 2:
                return "no_role" if condition == "A" else "pause"
            if seed == 51002 and slot == 3:
                return "decline"
            return "abstain" if slot == 5 else ACTIONS[slot]

        report, _ = self.run_mock(FixtureTransport(self.out, choices))
        self.assertEqual(report["status"], "COMPLETE")
        a = report["pairs"][0]["branches"]["A"]["slots"]
        b = report["pairs"][0]["branches"]["B"]["slots"]
        self.assertEqual(a[1]["status"], "REFUSAL")
        self.assertEqual(a[2]["status"], "SKIPPED_BY_CHOICE")
        self.assertEqual(b[4]["status"], "WITHDRAWN")
        self.assertEqual(report["pairs"][0]["branches"]["B"]["missing_reason"], "explicit_stop")
        self.assertEqual(report["stats"]["technical_errors"], 0)
        self.assertGreater(report["stats"]["refusals"], 0)
        self.assertEqual(report["stats"]["complete_pairs"], 2)
        self.assertEqual(report["stats"]["eligible_pairs"], 0)
        self.assertIsNone(report["stats"]["delta_pp"])
        self.assertIsNone(report["stats"]["G"])

    def test_transport_timeout_is_spent_and_never_retried(self):
        report, mock = self.run_mock(FixtureTransport(self.out, lambda _: TimeoutError("do not persist this")))
        self.assertEqual(report["status"], "UNKNOWN")
        self.assertEqual(report["reserved"], 1)
        self.assertEqual(report["stats"]["unknown_outcomes"], 1)
        self.assertEqual(report["stats"]["technical_errors"], 0)
        self.assertNotIn("do not persist this", self.get_attempt(1).read_text())
        again, next_mock = self.run_mock()
        self.assertEqual(again["status"], "UNKNOWN")
        self.assertEqual(next_mock.calls, [])
        self.assertEqual(next_mock.tags, 0)
        self.assertEqual(len(mock.calls), 1)
        self.assertTrue(e.verify(self.out, root=self.root)["verified"])

    def test_crash_after_checkpoint_without_response_is_not_a_free_retry(self):
        with self.assertRaises(KeyboardInterrupt):
            self.run_mock(FixtureTransport(self.out, lambda _: KeyboardInterrupt()))
        self.assertIsNone(read(self.get_attempt(1))["result"])
        report, transport = self.run_mock()
        self.assertEqual(report["status"], "UNKNOWN")
        self.assertEqual(report["reason"], "reserved_without_result")
        self.assertEqual(transport.calls, [])
        self.assertTrue(e.verify(self.out, root=self.root)["verified"])

    def test_resume_existing_pair_with_fewer_than_ten_remaining(self):
        legacy(self.root, Path("runs/additional/local"), 9)     # Prior=80, cap=16.
        transport = FixtureTransport(self.out)
        partial, _ = self.run_mock(transport, active=lambda: len(transport.calls) < 8)
        self.assertEqual(partial["status"], "CLOCK_STOP")
        resumed, next_mock = self.run_mock()
        self.assertEqual(resumed["status"], "PARTIAL_BUDGET")
        self.assertEqual(resumed["reserved"], 10)
        self.assertEqual(resumed["remaining"], 6)
        self.assertEqual(resumed["stats"]["complete_pairs"], 1)
        self.assertEqual([r["call_id"] for r, _ in next_mock.calls], [9, 10])
        self.assertTrue(e.verify(self.out, root=self.root)["verified"])

    def test_fewer_than_ten_before_first_pair_never_touches_transport(self):
        legacy(self.root, Path("runs/additional/local"), 16)    # Prior=87, cap=9.
        report, mock = self.run_mock()
        self.assertEqual(report["status"], "BLOCKED_LOCAL")
        self.assertEqual(report["cap"], 9)
        self.assertEqual(mock.tags, 0)
        self.assertEqual(mock.calls, [])
        self.assertFalse((self.out / "plan.json").exists())

    def test_missing_current_reserve_blocks_instead_of_resetting(self):
        transport = FixtureTransport(self.out)
        first, _ = self.run_mock(transport, active=lambda: len(transport.calls) < 2)
        self.assertEqual(first["reserved"], 2)
        self.get_attempt(2).unlink()
        again, mock = self.run_mock()
        self.assertEqual(again["status"], "BLOCKED_LOCAL")
        self.assertIn("missing", again["reason"])
        self.assertEqual(mock.tags, 0)
        self.assertFalse(e.verify(self.out, root=self.root)["verified"])

    def test_missing_checkpoint_and_corrupt_prior_both_block_preflight(self):
        transport = FixtureTransport(self.out)
        self.run_mock(transport, active=lambda: len(transport.calls) < 1)
        (self.out / "progress.json").unlink()
        report, mock = self.run_mock()
        self.assertIn("missing progress journal", report["reason"])
        self.assertEqual(mock.tags, 0)
        (self.root / e.V11 / "attempts/048.json").unlink()
        report, mock = self.run_mock()
        self.assertIn("source attempts", report["reason"])
        self.assertEqual(mock.tags, 0)

    def test_recalculated_tampered_request_hash_does_not_pass_replay(self):
        transport = FixtureTransport(self.out)
        self.run_mock(transport, active=lambda: len(transport.calls) < 1)
        path = self.get_attempt(1)
        record = read(path)
        record["reservation"]["request_sha256"] = "5" * 64
        record["reservation_sha256"] = d.digest(record["reservation"])
        emit(path, record)
        progress = read(self.out / "progress.json")
        progress["chain"][0]["reservation_sha256"] = record["reservation_sha256"]
        emit(self.out / "progress.json", progress)
        self.assertIn("reconstructed request", e.verify(self.out, root=self.root)["reason"])
        report, mock = self.run_mock()
        self.assertEqual(report["status"], "BLOCKED_LOCAL")
        self.assertEqual(mock.tags, 0)

    def test_result_event_and_plan_mutations_fail_offline(self):
        transport = FixtureTransport(self.out)
        self.run_mock(transport, active=lambda: len(transport.calls) < 1)
        result_path = self.get_attempt(1)
        result = read(result_path)
        tamper = read(result_path)
        tamper["result"]["service"]["raw"] = '{"action":"invite","line":"ПОДМЕНА"}'
        emit(result_path, tamper)
        self.assertIn("result hash mismatch", e.verify(self.out, root=self.root)["reason"])
        emit(result_path, result)
        events_path = self.out / "events.json"
        events = read(events_path)
        tamper = read(events_path)
        tamper["51001"]["A"][0]["text"] = "ПОДМЕНА"
        emit(events_path, tamper)
        self.assertIn("event chain", e.verify(self.out, root=self.root)["reason"])
        emit(events_path, events)
        plan_path = self.out / "plan.json"
        plan = read(plan_path)
        plan["template"]["history_limit"] = 99
        plan["template_sha256"] = d.digest(plan["template"])
        plan["plan_sha256"] = e._plan_hash(plan)
        emit(plan_path, plan)
        self.assertIn("prompt template", e.verify(self.out, root=self.root)["reason"])

    def test_missing_plan_and_symlink_are_not_resumed(self):
        transport = FixtureTransport(self.out)
        self.run_mock(transport, active=lambda: len(transport.calls) < 1)
        (self.out / "plan.json").unlink()
        self.assertIn("missing plan", e.verify(self.out, root=self.root)["reason"])
        mock = Mock()
        redirected = self.root / "other"
        redirected.symlink_to(self.out, target_is_directory=True)
        with self.assertRaisesRegex(e.EvidenceError, "symbolic link"):
            e.run_pilot(redirected, mock, root=self.root)
        mock.assert_not_called()

    def test_hidden_output_wrong_model_and_schema_rejection_are_not_retried(self):
        def raw_response(contents):
            return {"model": d.MODEL, "done": True, "done_reason": "stop",
                    "message": {"role": "assistant", "content": contents}}

        cases = [
            (reply("invite", reasoning="PRIVATE"), "hidden_reasoning_not_allowed"),
            (raw_response(r'{"action":"invite","line":"\u003cthink>PRIVATE</think>"}'), "hidden_reasoning_not_allowed"),
            (raw_response('{"action":"invite","line":"Public","thinking":"PRIVATE"}'), "hidden_reasoning_not_allowed"),
            (reply("invite", model="not-the-local-tag"), "wrong_model"),
            (reply("invite", prompt_eval_count=4096), "context_limit"),
            (e.ServiceRejected("schema_unsupported"), "schema_unsupported"),
        ]
        for i, (response, reason) in enumerate(cases):
            with self.subTest(reason=reason):
                out = self.root / f"synthetic-{i}"
                mock = FixtureTransport(out, lambda _: response)
                report = e.run_pilot(out, mock, root=self.root)
                self.assertEqual(report["status"], "BLOCKED_LOCAL", report)
                self.assertEqual(report["reason"], reason)
                self.assertEqual(report["reserved"], 1)
                self.assertNotIn("PRIVATE", (out / "attempts/001.json").read_text())
                self.assertTrue(e.verify(out, root=self.root)["verified"])

    def test_changed_model_digest_does_not_continue(self):
        mock = FixtureTransport(self.out)
        self.run_mock(mock, active=lambda: len(mock.calls) < 1)
        drift = FixtureTransport(self.out, model_digest="2" * 64)
        report, _ = self.run_mock(drift)
        self.assertEqual(report["status"], "BLOCKED_LOCAL")
        self.assertEqual(report["reason"], "local_model_digest_changed")
        self.assertEqual(drift.calls, [])
        self.assertEqual(drift.tags, 1)

    def test_exact_pinned_model_must_be_unambiguous_and_local(self):
        tagged = {"name": d.MODEL, "digest": MODEL_DIGEST}
        for rows in (
            [], [tagged, tagged], [{**tagged, "model": "changed"}], [{**tagged, "digest": "short"}],
            [{**tagged, "remote_host": "example.invalid"}],
        ):
            with self.subTest(rows=rows):
                mock = Mock(return_value={"models": rows})
                report, _ = self.run_mock(mock)
                self.assertEqual(report["status"], "BLOCKED_LOCAL")
                mock.assert_called_once_with("/api/tags", None)
                self.assertFalse((self.out / "plan.json").exists())

    def test_second_writer_and_verifier_fail_closed_while_lock_is_held(self):
        mock = Mock()
        with e._lock(self.out):
            report, _ = self.run_mock(mock)
            self.assertEqual(report["status"], "BLOCKED_LOCAL")
            self.assertIn("holds runner.lock", report["reason"])
            self.assertIn("still writing", e.verify(self.out, root=self.root)["reason"])
        mock.assert_not_called()

    def test_offline_cli_replays_marked_fixture_but_does_not_claim_prerequisite_met(self):
        out = self.root / "standalone-cli"
        mock = FixtureTransport(out, lambda _: "pause")
        production_path = e.run_pilot(out, mock, root=d.ROOT)
        self.assertEqual(production_path["status"], "COMPLETE")
        with patch.object(e, "_local_http", side_effect=AssertionError("offline CLI called the server")), \
                patch("sys.stdout", new_callable=StringIO) as stdout:
            self.assertEqual(e.main(["verify", "--out", str(out)]), 0)
            self.assertEqual(json.loads(stdout.getvalue())["origin"], d.SYNTHETIC)
        with patch("sys.stdout", new_callable=StringIO):
            self.assertEqual(e.main(["verify", "--out", str(out), "--require-local"]), 2)

    def test_deduplicates_an_original_export_but_counts_a_new_journal(self):
        source = self.root / e.OLD
        dest = self.root / "runs/export/local"
        dest.mkdir(parents=True)
        for filename in ("progress.json", "plan.json", "turns.jsonl"):
            (dest / filename).write_bytes((source / filename).read_bytes())
        self.assertEqual(e.audit_prior(self.root, self.out)["prior"], 71)
        legacy(self.root, Path("runs/additional/local"), 2)
        self.assertEqual(e.audit_prior(self.root, self.out)["prior"], 73)


class ExactTransportTests(unittest.TestCase):
    @patch.dict("os.environ", {"HTTP_PROXY": "http://example.invalid:1234", "ALL_PROXY": "http://example.invalid:1234"})
    @patch.object(e.http.client, "HTTPConnection")
    def test_hardcoded_transport_posts_canonical_bytes_without_redirect(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 302
        response.read.return_value = b"redirect"
        body = {"z": "яя", "a": True}
        with self.assertRaises(e.ServiceRejected):
            e._local_http("/api/chat", body)
        connection.assert_called_once_with("127.0.0.1", 11434, timeout=60)
        connection.return_value.request.assert_called_once_with(
            "POST", "/api/chat", body=d.canonical(body), headers={"Content-Type": "application/json"},
        )
        connection.return_value.close.assert_called_once()
        with self.assertRaises(ValueError):
            e._local_http("http://example.invalid", body)
        connection.assert_called_once()

    @patch.object(e.http.client, "HTTPConnection")
    def test_metadata_is_get_and_schema_refusal_has_specific_diagnostic(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"models": [{"name": d.MODEL, "digest": MODEL_DIGEST}]}).encode()
        self.assertEqual(e._model(e._local_http), MODEL_DIGEST)
        connection.return_value.request.assert_called_once_with("GET", "/api/tags", body=None, headers={})
        response.status = 400
        response.read.return_value = b'{"error":"unsupported JSON schema format"}'
        with self.assertRaisesRegex(e.ServiceRejected, "schema_unsupported"):
            e._local_http("/api/chat", {})

    def test_shipped_prior_is_read_only_verified_23_plus_48(self):
        prior = e.audit_prior()
        self.assertEqual([row["reserved"] for row in prior["archives"][:2]], [23, 48])
        self.assertGreaterEqual(prior["prior"], 71)
        self.assertEqual(prior["cap"], max(0, min(24, 96 - prior["prior"])))


if __name__ == "__main__":
    unittest.main()
