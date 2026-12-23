import unittest
from dataclasses import replace

from psyforge.pf4.pf150_schedule import COUNT, probe, schedule
from psyforge.pf4.pf150_story import TOPICS, build_story_record, simulate_schedule


class ScheduleProbeTest(unittest.TestCase):
    def test_isolated_default_matches_persisted_story_content(self):
        baseline = build_story_record("A")
        probe_record = simulate_schedule("A", TOPICS)
        for key in ("events", "state", "summary"):
            self.assertEqual(probe_record[key], baseline[key])

    def test_a_promise_is_not_fulfilled_without_available_channel(self):
        before = simulate_schedule("B", TOPICS)
        after = simulate_schedule("B", (replace(TOPICS[0], channel_available=False), *TOPICS[1:]))
        self.assertNotEqual(before["schedule_hash"], after["schedule_hash"])
        self.assertEqual(before["events"][2]["decision"], after["events"][2]["decision"])
        self.assertEqual(after["state"]["evening.promise"]["status"], "missed")
        self.assertIn("не отправлено", after["events"][2]["follow_up"])
        self.assertEqual(before["state"]["evening.promise"]["status"], "fulfilled")
        self.assertEqual(build_story_record("B")["state"]["evening.promise"]["status"], "fulfilled")

    def test_fifty_distinct_pairs_are_stable_and_comparable(self):
        report = probe()
        self.assertEqual(report["distinct_paired_schedules"], COUNT)
        self.assertEqual(len({p["schedule_hash"] for p in report["pairs"]}), COUNT)
        self.assertGreater(report["blocked_notify_attempts"], 0)
        self.assertEqual(report["model_requests"], 0)
        self.assertEqual(report["people_observed"], 0)
        self.assertEqual(report, probe())
        with self.assertRaises(ValueError):
            schedule(COUNT + 1)


if __name__ == "__main__":
    unittest.main()
