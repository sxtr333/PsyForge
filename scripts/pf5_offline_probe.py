#!/usr/bin/env python3
"""Run controlled authored PF5 schedules through the production reducer.

No generative transport, random ranking, or observation about a real person.
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from psyforge.pf5 import branches, world
from psyforge.pf5.bridge import _write


def _play(state: dict, actions: list) -> dict:
    for action in actions:
        if isinstance(action, tuple):
            state = world.reduce(state, *action)
        else:
            state = world.reduce(state, action)
    return state


def _row(i: int) -> dict:
    seed = 52000 + i
    channel_open = i % 3 != 0
    withdraw = i % 7 == 0
    memory_on = i % 4 != 0 and not withdraw
    order = ("B", "A") if i % 2 else ("A", "B")
    base = _play(world.initial_state("S01", channel=channel_open, seed=seed),
                 ["begin", "note_lateness", "offer_figures", "no_figures"])
    outputs = {}
    for label in order:
        branch = branches.fork(base, branch_id="probe:" + label)
        state = _play(branch, ["question_" + label.lower()])
        if withdraw:
            state = _play(state, ["pause", "advance_world", "contact", "check_delivery", "advance_world", "skip_return"])
        else:
            state = _play(state, ["hold", "keep_placement", "close_meeting", "advance_world", "contact", "check_delivery",
                                  "advance_world", "enter_return",
                                  *(["permit_memory", "recall"] if memory_on else ["decline_memory"]),
                                  "end_return"])
        assert branches.verify(state)
        outputs[label] = state
    a, b = outputs["A"], outputs["B"]
    assert a["world_hash"] == b["world_hash"] and a["prefix_hash"] == b["prefix_hash"]
    assert a["facts"] == b["facts"] and a["objects"] == b["objects"]
    assert a["facts"]["request_received"] == channel_open and not a["facts"]["time_confirmed"]
    assert all(any(e["type"] == "recall" for e in state["events"]) == memory_on for state in (a, b))
    delivery = next(e for e in a["events"] if e["action"] == "check_delivery")
    shared = branches.common_prefix(a, b)
    assert shared["hash"] == a["prefix_hash"]
    return {
        "seed": seed, "order": list(order), "world_sha256": a["world_hash"], "prefix_sha256": a["prefix_hash"],
        "channel_available": channel_open, "pause": withdraw, "recall_permission": memory_on,
        "matching_facts": a["facts"] == b["facts"], "receipt": a["facts"]["request_received"],
        "time_confirmed": a["facts"]["time_confirmed"], "delivery_event_A": delivery["id"],
        "terminal_hashes": {key: state["content_hash"] for key, state in outputs.items()},
    }


def run() -> dict:
    rows = [_row(i) for i in range(50)]
    return {
        "origin": "SYNTHETIC_OFFLINE_PRODUCTION_REDUCER", "generations": 0, "rows": rows,
        "pairs": len(rows), "distinct_external_schedules": len({row["world_sha256"] for row in rows}),
        "matching_facts": sum(row["matching_facts"] for row in rows),
        "blocked_channels": sum(not row["channel_available"] for row in rows),
        "receipts": sum(row["receipt"] for row in rows), "paused_routes": sum(row["pause"] for row in rows),
        "permitted_recalls": sum(row["recall_permission"] for row in rows),
        "confirmed_times": sum(row["time_confirmed"] for row in rows),
        "interpretation": "Внутри пары факты и решения одинаковы. Вопрос A/B не меняет последствия, "
                          "если наблюдаемое действие не изменилось. Это тест правил, а не эффект вмешательства.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "runs/pf5-s01/schedule-probe.json")
    destination = parser.parse_args().out
    result = run()
    _write(destination, result)
    print({k: v for k, v in result.items() if k != "rows"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
