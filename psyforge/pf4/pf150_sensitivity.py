"""Replay-only sensitivity audit of the actual authored PF150 story.

The story reducer is coupled to its module-level TOPICS, so this checks
one canonical outside calendar, not 50 variations. No global patching,
model calls, persisted user forks, or archive inputs are needed.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any

from psyforge.pf4 import pf150_story as story


OUTPUT = story.REPO_ROOT / "runs/pf150-current/story-sensitivity.json"
EXPECTED_FORKS = 32
MEMORY_STEPS = (5, 9, 13, 17)
OUTSIDE_FIELDS = ("step", "scene_type", "topic", "title", "timeline_lane", "location",
                  "partner_id", "observation", "observed_by")
MEMORY_FIELDS = ("decision", "follow_up", "memory_links", "available_information", "causes")


class AuditError(ValueError):
    """A story or report invariant failed; do not emit a passing report."""


def _require(condition: bool, context: str) -> None:
    if not condition:
        raise AuditError(context)


def _digest(value: Any) -> str:
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _without(row: dict, fields: tuple[str, ...]) -> dict:
    return {key: value for key, value in row.items() if key not in fields}


def _verify_journal(record: dict, timeline: list[dict]) -> None:
    """Verify source facts, causal ordering and state replay independently."""
    events = record["events"]
    _require(len(events) == len(timeline), "Lost calendar slots")
    state: dict = {}
    seen: dict = {}
    for row, slot in zip(events, timeline, strict=True):
        eid = row["event_id"]
        _require(eid == slot["id"] and eid not in seen and
                 all(row[key] == slot[key] for key in OUTSIDE_FIELDS), f"{eid}: outside calendar changed")
        _require(row["source"] == story.SOURCE and row["provenance"]["kind"] == "authored",
                 f"{eid}: non-authored source")
        _require(all(cause["event_id"] in seen for cause in row["causes"]), f"{eid}: non-past cause")
        _require(all(fact["event_id"] == eid or fact["event_id"] in seen
                     for fact in row["available_information"]), f"{eid}: future or unavailable information")
        for link in row["memory_links"]:
            source = seen.get(link["event_id"], {})
            note = seen.get(link["note_event_id"], {}).get("note") or {}
            _require(link["owner"] == note.get("owner") == "roman"
                     and note.get("seen_by") == ["roman"]
                     and link["event_id"] == note.get("source_event_id")
                     and link["quote"] == note.get("quote") == source.get("decision", {}).get("line")
                     and link["quote"] in row["decision"]["line"]
                     and link["quote"] not in row["prompt_visible"], f"{eid}: invalid own-memory link")
        for change in row["state_changes"]:
            field = change["field"]
            _require(change["event_id"] == eid and change["before"] == state.get(field),
                     f"{eid}: state change has no matching predecessor")
            state[field] = change["after"]
        seen[eid] = row
    _require(state == record["state"], "Final state differs from journal replay")


def _verify_memory_switch(on: dict, off: dict, timeline: list[dict]) -> list[int]:
    _verify_journal(off, timeline)
    _require(off["state"] == on["state"] and off["summary"] == on["summary"],
             "Turning memory off changed obligations or final state")
    differences = []
    for left, right in zip(on["events"], off["events"], strict=True):
        _require(not right["memory_links"], f"{right['event_id']}: memory is still visible")
        if left != right:
            _require(_without(left, MEMORY_FIELDS) == _without(right, MEMORY_FIELDS),
                     f"{right['event_id']}: memory toggle changed non-memory inputs")
            differences.append(left["step"])
    _require(tuple(differences) == MEMORY_STEPS, f"Unexpected memory events: {differences}")
    return differences


def _verify_fork(base: dict, fork: dict, timeline: list[dict]) -> list[int]:
    _verify_journal(fork, timeline)
    step = fork["step"]
    shared = base["events"][:step - 1]
    _require(fork["events"][:step - 1] == shared and fork["prefix_hash"] == _digest(shared),
             f"{fork['id']}: shared prefix changed")
    _require(fork["base_record_hash"] == _digest(base) and
             fork["schedule_hash"] == base["schedule_hash"] == _digest(timeline),
             f"{fork['id']}: wrong base or calendar hash")
    roots: set[str] = set()
    differences = []
    for left, right in zip(base["events"], fork["events"], strict=True):
        if left == right:
            continue
        eid = left["event_id"]
        if left["step"] == step:
            _require(right["decision"]["action"] == fork["action"] != left["decision"]["action"],
                     f"{eid}: fork did not change the selected action")
        else:
            edges = {cause["event_id"] for row in (left, right) for cause in row["causes"]}
            _require(bool(edges & roots), f"{eid}: changed with no causal link to the fork")
        differences.append(left["step"])
        roots.add(eid)
    _require(bool(differences) and differences[0] == step and differences == fork["changed_steps"],
             f"{fork['id']}: changed-step inventory differs")
    return differences


def _projection(records: tuple[dict, dict], ids: tuple[str, str], labels: tuple[str, str]) -> dict:
    # This pure renderer accepts display aliases independently of the records'
    # policy IDs. No Godot branch selector or authored prose is rewritten.
    exp, scenes = story._project(dict(zip(ids, records, strict=True)), "SENSITIVITY",
                                 dict(zip(ids, labels, strict=True)), list(ids), 1)
    frames = scenes[str(story.SEED)]["branches"]
    return {
        "timeline": exp["timeline"], "schedule_hash": exp["schedule_hash"], "differences": exp["differences"],
        "arms": [{"episodes": [_without(row, ("arm",)) for row in exp["episodes"] if row["arm"] == arm],
                  "frames": frames[arm], "summary": exp["summary"][arm]} for arm in ids],
    }


def _verify_identical_responses(left: dict, right: dict) -> None:
    control = _projection((left, right), ("A", "B"), ("A", "B"))
    renamed = _projection((left, right), ("alpha", "beta"), ("Первый", "Второй"))
    _require(control == renamed and control["arms"][0] == control["arms"][1]
             and all(not any(row[key] for key in ("action", "reply", "journal"))
                     for row in control["differences"]), "Identical responses showed a difference")


def _deadline_cmp(base: dict, fork: dict) -> list[dict]:
    """Compare only shared, matured promises to the same person at the same deadline."""
    def matured(record: dict) -> dict:
        return {(p["source_event_id"], p["due"], p["owner"], p["recipient"]): p
                for key, p in record["state"].items()
                if key.endswith(".promise") and p["status"] in ("fulfilled", "missed")}

    left, right = matured(base), matured(fork)
    rows = []
    for key in sorted(left.keys() & right.keys()):
        x, y = left[key], right[key]
        a, b = x["status"], y["status"]
        result = ("both_fulfilled" if a == b == "fulfilled" else "both_missed" if a == b == "missed"
                  else "base_fulfilled_only" if a == "fulfilled" else "fork_fulfilled_only")
        rows.append({"promise_event_id": key[0], "deadline": key[1], "base_status": a,
                     "fork_status": b, "result": result,
                     "base_settled_event_id": x["settled_event_id"], "fork_settled_event_id": y["settled_event_id"]})
    return rows


def _witness(case: dict, deadline: dict, base: dict, fork: dict) -> dict:
    def event(record: dict, eid: str) -> dict:
        row = next(row for row in record["events"] if row["event_id"] == eid)
        return {"event_id": eid, "observation": row["observation"], "decision": row["decision"],
                "follow_up": row["follow_up"], "causes": row["causes"]}

    return {"arm": case["arm"], "fork_step": case["step"], "fork_id": case["fork_id"],
            "chosen_action": {"base": case["before"], "fork": case["after"]},
            "deadline": deadline, "base": event(base, deadline["base_settled_event_id"]),
            "fork": event(fork, deadline["fork_settled_event_id"])}


def _witnesses_same_action(canon: dict) -> dict:
    left, right = canon["C"]["events"][1:3], canon["A"]["events"][1:3]
    _require(left[0]["decision"]["action"] == right[0]["decision"]["action"]
             and left[0]["decision"]["line"] != right[0]["decision"]["line"]
             and left[1] == right[1], "C/A same-action example no longer matches")
    return {"event_id": left[0]["event_id"], "action": left[0]["decision"]["action"],
            "C_line": left[0]["decision"]["line"], "A_line": right[0]["decision"]["line"],
            "same_next_event": left[1]["event_id"], "same_next_action": left[1]["decision"]["action"]}


def build_sensitivity_report() -> dict:
    exp, _ = story.build_story_experiment()
    timeline = exp["timeline"]
    expected_hash = _digest(timeline)
    canon = {arm: story.build_story_record(arm) for arm in story.ARMS}
    cases, witnesses = [], {}
    deadline_counts: Counter = Counter()
    memory: dict = {}
    for arm, base in canon.items():
        _verify_journal(base, timeline)
        _require(base["schedule_hash"] == expected_hash, f"{arm}: calendar digest mismatch")
        _verify_identical_responses(base, story.build_story_record(arm))
        memory[arm] = _verify_memory_switch(base, story.build_story_record(arm, use_memory=False), timeline)
        for row in base["events"]:
            original = row["decision"]["action"]
            step = row["step"]
            for choice in row["available_actions"]:
                action = choice["action"]
                if action == original:
                    continue
                fork = story.fork_story(arm, step, action)
                story.build_fork_experiment(fork)  # Runs the persisted-record validator.
                differences = _verify_fork(base, fork, timeline)
                # Direct uncached replay with the exact same author choices,
                # including the override; no reuse of prior event objects.
                uncached = story._record(arm, step=step, action=action)
                _require(all(uncached[key] == fork[key] for key in ("events", "state", "summary")),
                         f"{arm} {step}: cached and direct replays differ")
                _verify_identical_responses(fork, {**fork, **uncached})
                off = story._record(arm, step=step, action=action, use_memory=False)
                memory_differences = _verify_memory_switch(fork, off, timeline)
                pair = (base, fork)
                original_view = _projection(pair, ("A", "B"), ("Как было", "Мой вариант"))
                renamed_view = _projection(pair, ("source", "alternative"), ("Переименовано 1", "Переименовано 2"))
                _require(original_view == renamed_view, f"{arm} {step}: projection depends on display name")
                deadlines = _deadline_cmp(base, fork)
                case = {"arm": arm, "step": step, "fork_id": fork["id"], "before": original, "after": action,
                        "changed_steps": differences, "memory_off_changed_steps": memory_differences,
                        "matched_deadlines": deadlines}
                cases.append(case)
                for deadline in deadlines:
                    result = deadline["result"]
                    deadline_counts[result] += 1
                    prev = witnesses.get(result)
                    # Demonstrate opposing directions within the same canon
                    # arm, and ties where a different, non-deadline choice changed.
                    if (prev is None or
                            (step == 20 and result.startswith("both") and prev["fork_step"] != 20) or
                            (result.endswith("_only") and arm == "B" and prev["arm"] != "B")):
                        witnesses[result] = _witness(case, deadline, base, fork)
        _require(base == story.build_story_record(arm), f"{arm}: the canonical journal was modified")
    _require(len(cases) == EXPECTED_FORKS and len({case["fork_id"] for case in cases}) == EXPECTED_FORKS,
             "Unexpected number of distinct reachable PF150-v1 forks")
    return {
        "schema": "pf150-story-sensitivity-v1", "status": "PASS",
        "source": story.SOURCE, "model_calls": 0, "human_subjects": 0, "treatment_comparison": False,
        "scope": "all single-action forks reachable from canonical C/A/B on one fixed calendar",
        "schedule_audit": {
            "status": "UNVERIFIED", "requested_distinct_schedules": 50,
            "distinct_schedules_checked": 1, "canonical_schedule_hash": expected_hash,
            "reason": "The reducer and state keys read a fixed TOPICS tuple; custom timeline rows alone do not set deadlines.",
            "minimal_api_change": (
                "Add keyword-only calendar fixture (immutable tuple of the four Topic entries, canonical default) "
                "to build_story_record and fork_story; pass it through _record, _calendar, _event and the topic-key "
                "helpers (_k, _reads). Generate prompts, slot rows, due times, and dependency keys from that single fixture. "
                "Hash the whole fixture (including scheduling inputs not shown in the timeline), use the same fixture "
                "in both arms and include its identity in validation; keep the archive/canonical default unchanged."
            ),
            "proposed_design_not_run": (
                "Take a fixed 5 × 5 × 2 factorial grid of evening shift-end times, concierge closing times, "
                "and parcel shift-end times. Keep all other facts fixed and preserve chronological feasibility. "
                "Require 50 distinct fixture hashes and exact outside-fact equality within each pair. "
                "Treat outcomes that are unchanged by these external shifts as ties, not new evidence of an effect."
            ),
        },
        "checks": {
            "reachable_fork_pairs": len(cases), "pairs_by_canonical_arm": dict(Counter(case["arm"] for case in cases)),
            "same_external_calendar_pairs": len(cases), "prefix_hashes_verified": len(cases),
            "dependent_suffix_pairs": len(cases), "direct_replay_pairs": len(cases),
            "projection_rename_pairs": len(cases), "identical_response_control_pairs": len(canon) + len(cases),
            "canonical_memory_off_pairs": len(memory), "fork_memory_off_pairs": len(cases),
            "canonical_memory_off_changed_steps": memory,
        },
        "deadline_comparison": {
            "scope": "Only promises that mature on both sides with the same source event, due time, owner, and recipient.",
            "not_independent_repetitions": True,
            "counts": {name: deadline_counts[name] for name in
                       ("base_fulfilled_only", "fork_fulfilled_only", "both_fulfilled", "both_missed")},
            "matched_deadline_observations": sum(deadline_counts.values()),
            "pairs_with_no_matching_matured_deadline": sum(not case["matched_deadlines"] for case in cases),
            "examples": witnesses,
        },
        "same_action_different_utterance": _witnesses_same_action(canon),
        "cases": cases,
    }


def _main() -> None:
    report = build_sensitivity_report()
    # Publish successful results atomically, at the one PF150 output path.
    _require(OUTPUT.parent.resolve() == OUTPUT.parent, "PF150 output directory is redirected")
    with tempfile.NamedTemporaryFile(dir=OUTPUT.parent, mode="w", encoding="utf-8", delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(report, handle, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
            handle.write("\n")
            handle.flush()
            temp.replace(OUTPUT)
        finally:
            temp.unlink(missing_ok=True)
    print(f"{report['status']}: {report['checks']['reachable_fork_pairs']} paired forks, "
          f"{report['schedule_audit']['distinct_schedules_checked']} schedule · {OUTPUT}")


if __name__ == "__main__":
    _main()
