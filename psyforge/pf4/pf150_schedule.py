"""Probe the authored story reducer with 50 paired synthetic schedules.

This is an offline consistency check. It never uses the Qwen journal or
writes story forks, and the number of schedules is not a sample of people.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
from typing import Any

from psyforge.pf4.pf150_story import TOPICS, Topic, simulate_schedule

COUNT = 50


def _time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def schedule(number: int) -> tuple[Topic, ...]:
    if type(number) is not int or not 1 <= number <= COUNT:
        raise ValueError(f"Номер расписания от 1 до {COUNT}")
    result = []
    for i, topic in enumerate(TOPICS):
        deadline = 16 * 60 + (19 * i + number) % 95
        cancelled_at = 18 * 60 + 30 + (3 * number + 11 * i) % 70
        new_shift_end = max(cancelled_at + 20, 19 * 60 + 15 + (5 * number + 8 * i) % 73)
        place = ("Окно соседки", "Приём конвертов", "Окно выдачи", "Приём заказов")[i]
        result.append(replace(
            topic, due=_time(deadline),
            shift=f"Изменили график: окончание смены переносится с {_time(deadline - 20)} на {_time(new_shift_end)}.",
            fixed_outcome=f"{place} закрывается в {_time(cancelled_at)}.",
            channel_available=(number + 3 * i) % 7 not in (0, 1),
        ))
    return tuple(result)


def _external(data: dict) -> list:
    return [(e["event_id"], e["observation"], e["observed_by"]) for e in data["events"]]


def _counts(data: dict) -> dict:
    values = data["summary"]
    return {
        "due": values["settled_promises"],
        "fulfilled": values["fulfilled_promises"],
        "missed": values["missed_promises"],
        "refusals_observed": values["explicit_refusals"],
        "refusals_accepted": values["accepted_refusals"],
    }


def probe() -> dict[str, Any]:
    pairs = []
    blocked_attempts = []
    seen = set()
    for number in range(1, COUNT + 1):
        topics = schedule(number)
        left, right = (simulate_schedule(arm, topics) for arm in ("A", "B"))
        digest = left["schedule_hash"]
        if digest in seen or right["schedule_hash"] != digest or _external(left) != _external(right):
            raise ValueError(f"Расхождение общего расписания {number}")
        seen.add(digest)
        # Memory-off changes recalled quotes, not external facts or logged commitments.
        memory_off = simulate_schedule("A", topics, use_memory=False)
        if _external(memory_off) != _external(left) or _counts(left) != _counts(memory_off):
            raise ValueError(f"Неизолированное отключение памяти в расписании {number}")
        if any(event["memory_links"] for event in memory_off["events"]):
            raise ValueError(f"Отключённая память вернула ссылку в расписании {number}")
        for arm, record in zip(("A", "B"), (left, right), strict=True):
            for i, topic in enumerate(topics):
                turn = record["events"][4 * i + 2]
                if topic.channel_available or turn["decision"]["action"] != "notify":
                    continue
                status = record["state"].get(f"{topic.key}.promise", {}).get("status")
                if status != "missed":
                    raise ValueError(f"Сообщение без канала в расписании {number}, {arm}/{turn['event_id']}")
                blocked_attempts.append({
                    "schedule": number, "arm": arm, "event": turn["event_id"],
                    "observation": turn["observation"], "result": turn["follow_up"],
                })
        pairs.append({
            "number": number, "schedule_hash": digest,
            "A": _counts(left), "B": _counts(right),
            "memory_quotes_A": sum(bool(e["memory_links"]) for e in left["events"]),
        })
    return {
        "state": "PASS", "kind": "authored_schedule_probe", "distinct_paired_schedules": len(pairs),
        "external_facts_equal_within_pair": True,
        "memory_off_preserved_commitments": True,
        "blocked_notify_attempts": len(blocked_attempts),
        "example_blocked_notify": blocked_attempts[0] if blocked_attempts else None,
        "pairs": pairs, "model_requests": 0, "people_observed": 0,
        "limits": "Проверка автора сценария, не эффект упражнений. Решения заданы; смена меняет внешние ограничения.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="new report file, e.g. runs/pf150-current/schedule-probe.json")
    args = parser.parse_args()
    report = probe()
    if args.out:
        with args.out.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
    else:
        print(json.dumps({key: value for key, value in report.items() if key != "pairs"},
                         ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
