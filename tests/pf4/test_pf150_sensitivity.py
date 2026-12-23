from copy import deepcopy
import unittest

from psyforge.pf4 import pf150_sensitivity as sensitivity
from psyforge.pf4 import pf150_story as story


class StorySensitivityReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = sensitivity.build_sensitivity_report()

    def test_inventory_and_control_scopes(self):
        report = self.report
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["source"], "Сценарий · симулятор")
        self.assertEqual(report["model_calls"], 0)
        self.assertEqual(report["human_subjects"], 0)
        self.assertFalse(report["treatment_comparison"])
        self.assertEqual(report["schedule_audit"]["status"], "UNVERIFIED")
        self.assertEqual(report["schedule_audit"]["distinct_schedules_checked"], 1)
        self.assertEqual(report["schedule_audit"]["requested_distinct_schedules"], 50)
        checks = report["checks"]
        self.assertEqual(checks["pairs_by_canonical_arm"], {"C": 10, "A": 11, "B": 11})
        for field in ("reachable_fork_pairs", "same_external_calendar_pairs", "prefix_hashes_verified",
                      "dependent_suffix_pairs", "direct_replay_pairs", "projection_rename_pairs",
                      "fork_memory_off_pairs"):
            self.assertEqual(checks[field], 32)
        self.assertEqual(checks["identical_response_control_pairs"], 35)
        self.assertEqual(checks["canonical_memory_off_pairs"], 3)
        self.assertEqual(len({case["fork_id"] for case in report["cases"]}), 32)
        for case in report["cases"]:
            self.assertEqual(case["memory_off_changed_steps"], [5, 9, 13, 17])

    def test_shared_deadlines_both_directions_ties_and_no_applicable_pair(self):
        metric = self.report["deadline_comparison"]
        self.assertEqual(metric["matched_deadline_observations"], 44)
        self.assertEqual(metric["pairs_with_no_matching_matured_deadline"], 2)
        self.assertEqual(metric["counts"], {"base_fulfilled_only": 3, "fork_fulfilled_only": 2,
                                           "both_fulfilled": 23, "both_missed": 16})
        for kind, step, actions in (("base_fulfilled_only", 3, ("notify", "wait")),
                                    ("fork_fulfilled_only", 15, ("wait", "notify"))):
            example = metric["examples"][kind]
            self.assertEqual((example["arm"], example["fork_step"]), ("B", step))
            self.assertEqual(example["deadline"]["result"], kind)
            self.assertEqual(example["base"]["observation"], example["fork"]["observation"])
            self.assertEqual((example["base"]["decision"]["action"], example["fork"]["decision"]["action"]), actions)
        tied = metric["examples"]["both_fulfilled"]
        self.assertEqual(tied["fork_step"], 20)
        self.assertEqual(tied["chosen_action"], {"base": "respect", "fork": "pause"})
        self.assertEqual(tied["base"], tied["fork"])
        self.assertEqual(sensitivity._deadline_cmp(story.build_story_record("C"),
                                                  story.fork_story("C", 10, "ask")), [])
        same = self.report["same_action_different_utterance"]
        self.assertEqual((same["event_id"], same["action"], same["same_next_event"]), ("E002", "ask", "E003"))
        self.assertNotEqual(same["A_line"], same["C_line"])

    def test_report_is_reproducible_without_relying_on_saved_forks(self):
        self.assertEqual(self.report, sensitivity.build_sensitivity_report())


class StorySensitivityNegativeControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.timeline = story.build_story_experiment()[0]["timeline"]

    def test_external_fact_tamper_fails_even_with_same_calendar_hash(self):
        base = story.build_story_record("B")
        fork = story.fork_story("B", 2, "ask")
        fork["events"][2]["observation"] = "Изменённый внешний график"
        self.assertEqual(base["schedule_hash"], fork["schedule_hash"])
        with self.assertRaisesRegex(sensitivity.AuditError, "outside calendar changed"):
            sensitivity._verify_fork(base, fork, self.timeline)

    def test_an_unrelated_suffix_change_is_detected(self):
        base = story.build_story_record("B")
        fork = story.fork_story("B", 2, "ask")
        fork["events"][5]["follow_up"] = "Переписанный чужой эпизод"
        fork["changed_steps"] = sorted([*fork["changed_steps"], 6])
        with self.assertRaisesRegex(sensitivity.AuditError, "E006: changed with no causal link"):
            sensitivity._verify_fork(base, fork, self.timeline)

    def test_cross_branch_quote_is_detected_even_if_source_event_number_exists(self):
        base = story.build_story_record("B")
        other_line = story.build_story_record("A")["events"][1]["decision"]["line"]
        row = base["events"][4]
        row["memory_links"][0]["quote"] = other_line
        row["decision"]["line"] = f"Я сказал: «{other_line}»"
        with self.assertRaisesRegex(sensitivity.AuditError, "invalid own-memory link"):
            sensitivity._verify_journal(base, self.timeline)

    def test_names_or_different_wording_cannot_mask_changed_content(self):
        left = story.build_story_record("B")
        right = deepcopy(left)
        sensitivity._verify_identical_responses(left, right)
        right["events"][1]["decision"]["line"] += " Другое окончание."
        with self.assertRaisesRegex(sensitivity.AuditError, "Identical responses showed a difference"):
            sensitivity._verify_identical_responses(left, right)


if __name__ == "__main__":
    unittest.main()
