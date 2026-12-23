"""Adapt validated experiment data to the existing Godot room's pose contract."""
from __future__ import annotations

import json
from pathlib import Path
from statistics import fmean
from typing import Any

from PF4 import render
from psyforge.pf4.lab_data import build_lab_data
from psyforge.pf4.trials import load_engine_module

ARMS = ("C", "A", "B")
ROLES = ["Собеседник", "Роман", "Ведущий"]
LOCAL_POSES = {
    "listen": [0, .75, -72, "ожидание"],
    "ask": [-.7, .16, -64, "интерес"],
    "agree": [-.5, -.4, -80, "спокойствие"],
    "respect": [.24, .85, -67, "спокойствие"],
    "defer": [.68, .7, 25, "ожидание"],
}


def _read(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: нужен JSON-объект")
    return value


def _local_record(seed: int, by_turn: dict) -> dict:
    """Recreate pilot_report.py's pose mapping, including C and explicit gaps."""
    start = [[-2.45, -.66, 68, "интерес"], [0, .43, -60, "ожидание"],
             [2.48, -1.2, -52, "спокойствие"]]
    branches = {arm: [] for arm in ARMS}
    for arm, frames in branches.items():
        for step in range(1, 9):
            ep = by_turn.get((seed, step, arm), {})
            valid = ep.get("valid") is True
            action = ep.get("action") if valid else None
            staging = {}
            if ep.get("partner"):
                staging = {"staging": {"labels": [
                    ep["partner"], *ROLES[1:], "Наблюдатель 1", "Наблюдатель 2",
                ]}}
            frames.extend((
                {"speaker": ROLES[0], "line": ep.get("prompt_visible") or "", "poses": start, **staging},
                {"speaker": ROLES[1] if valid else ROLES[0],
                 "line": (ep.get("response_text") or "") if valid else "",
                 "action": action, "poses": [start[0], LOCAL_POSES.get(action, start[1]), start[2]],
                 **staging},
            ))
    return {"seed": seed, "roles": ROLES, "branches": branches}


def _ref_records(exp: dict, root: Path) -> dict:
    series = exp.get("series") or {}
    strategies = {row["id"]: row for row in series.get("strategies", [])}
    labels = series.get("arms", {})
    exp["condition_labels"] = {arm: key if key != "control" else "без упражнения"
                               for arm, key in labels.items() if isinstance(key, str)}
    exp["weekly"] = {arm: strategies[key]["weekly"] for arm, key in labels.items() if key in strategies}
    examples = {d["seed"]: d for d in (exp.get("metrics") or {}).get("examples", [])}
    scenes = {d["seed"]: d["scene_ref"] for d in exp.get("scenes", [])}
    by_turn = {(ep["seed"], ep["step"], ep["arm"]): ep for ep in exp["episodes"]}
    engine = load_engine_module()
    records = {}
    unavailable = []
    packaged = exp.get("id") == "REF-packaged"
    for seed in exp["seeds"]:
        example = examples.get(seed)
        if example is None:
            unavailable.append(seed)
            continue
        ab = render.scene(example)
        if not packaged:
            if seed not in scenes:
                unavailable.append(seed)
                continue
            # The packaged renderer's A/B recording remains the source of the
            # poses. A rejected record must never look like a replay of the RUN.
            ref = (root / scenes[seed]).resolve()
            try:
                if not ref.is_relative_to(root):
                    raise ValueError("сцена вне RUN")
                stored = _read(ref)
                if stored.get("seed", seed) != seed or stored["roles"] != ab["roles"] or any(
                    stored["branches"][side] != ab["branches"][side] for side in ("A", "B")
                ):
                    raise ValueError("сцена не соответствует эпизодам")
            except (OSError, ValueError, KeyError, TypeError):
                unavailable.append(seed)
                continue
            ab = stored
        control = engine.simulate(seed, engine.CONTROL)
        days = []
        for day, response in zip(example["days"], control, strict=True):
            step = day["week"]
            original = by_turn[seed, step, "C"]
            original.update(
                response_text=response["line"], action=response["action"], valid=True,
                missing_reason=None, key_after_response=day["need"], match=bool(response["ok"]),
                exercise=response["exercise"], memory=response["memory"],
            )
            days.append({**day, "A": response})
        ab["branches"]["C"] = render.scene({"seed": seed, "days": days})["branches"]["A"]
        records[str(seed)] = ab
    for ep in exp["episodes"]:
        mem = ep.get("memory") or {}
        ep["memory_refs"] = [name for name, strength in mem.items() if strength >= 0.05]
    if unavailable and not packaged:
        exp["unavailable_seeds"] = unavailable
    return records


def _local_records(exp: dict) -> dict:
    turns = {(ep["seed"], ep["step"], ep["arm"]): ep for ep in exp["episodes"]}
    seeds = exp["seeds"]
    valid = [ep for ep in turns.values() if ep.get("valid") is True]
    complete = [seed for seed in seeds if all(
        turns.get((seed, step, arm), {}).get("valid") is True
        for arm in ARMS for step in range(1, 9))]
    exp["condition_labels"] = {"C": "тема", "A": "две позиции", "B": "если — то"}
    counters = exp.get("counters") or {}
    for key, value in {
        "reserved": counters.get("reserved") or 0,
        "valid_calls": len(valid),
        "invalid_calls": counters.get("invalid_turns") or 0,
        "unlogged_calls": max(0, (counters.get("reserved") or 0) - (counters.get("logged") or 0)),
        "complete_triplets": len(complete),
    }.items():
        exp.setdefault(key, value)
    if "weekly" not in exp:
        exp["weekly"] = {
            arm: [fmean(turns[seed, step, arm]["match"] for seed in complete) if complete else None
                  for step in range(1, 9)]
            for arm in ARMS
        }
    if "delta_ba" not in exp:
        exp["delta_ba"] = 100 * fmean(
            turns[seed, step, "B"]["match"] - turns[seed, step, "A"]["match"]
            for seed in complete for step in range(5, 9)) if complete else None
    examples: dict[str, dict] = {}
    for seed in complete:
        for step in range(5, 9):
            a, b = turns[seed, step, "A"], turns[seed, step, "B"]
            if a["event_id"] != b["event_id"]:
                continue
            keys = []
            if a["match"] != b["match"]:
                keys.append("only_a" if a["match"] else "only_b")
            elif a["match"]:
                keys.append("both_match")
            else:
                keys.append("neither_match")
            if a["action"] == b["action"] and a["response_text"] != b["response_text"]:
                keys.append("same_action")
            for key in keys:
                examples.setdefault(key, {"seed": seed, "step": step})
    exp["comparison_examples"] = examples
    # Prefer an actual matched pair of replies on first paint even in PARTIAL.
    # Seed choice affects navigation only; experiment totals use all seeds.
    def importance(seed: int) -> tuple[bool, bool, int]:
        for step in range(5, 9):
            a, b = (turns.get((seed, step, arm), {}) for arm in ("A", "B"))
            if a.get("valid") and b.get("valid") and a["action"] != b["action"]:
                return seed in complete, True, 0
        return seed in complete, False, sum(ep["seed"] == seed for ep in valid)

    if valid:
        preferred = max(seeds, key=importance)
        exp["default_seed"] = preferred
        pair = next(((a, b, step) for a, b in (("A", "B"), ("A", "C"), ("C", "B"))
                     for step in range(1, 9)
                     if all(turns.get((preferred, step, side), {}).get("valid") for side in (a, b))
                     and turns[preferred, step, a]["event_id"] == turns[preferred, step, b]["event_id"]),
                    None)
        if pair:
            exp["default_pair"] = list(pair[:2])
            exp["default_step"] = pair[2]
        else:
            first = next(ep for ep in valid if ep["seed"] == preferred)
            exp["default_pair"] = [first["arm"], "A" if first["arm"] != "A" else "B"]
            exp["default_step"] = first["step"]
    elif seeds and exp.get("protocol_version") == "local-pilot-v1" and (
        (exp.get("invalid_calls") or 0) > 0 or (exp.get("reserved") or 0) > 0
    ):
        exp["diagnostics_only"] = True
        first = next((ep for ep in turns.values() if ep.get("missing_reason") not in (None, "not_recorded")), None)
        if first:
            exp["default_seed"] = first["seed"]
            exp["default_step"] = first["step"]
            exp["default_pair"] = [first["arm"], "A" if first["arm"] != "A" else "B"]
    if valid or exp.get("diagnostics_only") or exp.get("protocol_version") == "local-pilot-v1.1":
        return {str(seed): _local_record(seed, turns) for seed in seeds}
    return {}


def _fixture(data: dict, path: Path) -> None:
    scene = _read(path)
    seed = int(scene.get("seed", 0))
    arms = scene.get("branches", {})
    count = len(arms.get("A", []))
    if not count or count % 2 or any(len(frames) != count for frames in arms.values()):
        raise ValueError("--scene требует одинаковое чётное число кадров в ветках")
    exp_id = "FIXTURE"
    episodes = []
    for arm, frames in arms.items():
        for offset in range(0, count, 2):
            incoming, outgoing = frames[offset:offset + 2]
            episodes.append({
                "seed": seed, "arm": arm, "step": offset // 2 + 1,
                "frame_from": offset, "frame_to": offset + 1, "event_id": offset // 2,
                "prompt_visible": incoming["line"], "response_text": outgoing["line"],
                "valid": True, "action": outgoing.get("action"),
            })
    data.update(default_experiment=exp_id,
                records={exp_id: {str(seed): scene}},
                experiments=[{"id": exp_id, "origin": "fixture",
                              "episodes": episodes, "default_seed": seed}])


def make_launch_data(
    index_path: Path,
    scene_path: Path | None = None,
    *,
    local_v11: Path | None = None,
    story_store: Path | None = None,
) -> dict[str, Any]:
    data = build_lab_data(index_path, rejection_diagnostics=scene_path is None)
    if scene_path is not None:
        _fixture(data, scene_path)
        return data
    root = index_path.parent.resolve()
    records = {}
    experiments = []
    ref_unavailable = []
    for exp in data["experiments"]:
        origin = exp.get("origin")
        rendered = (_ref_records(exp, root) if origin == "reference" else
                    _local_records(exp) if origin == "ollama" else {})
        ref_unavailable.extend(exp.get("unavailable_seeds", ()))
        if rendered:
            records[exp["id"]] = rendered
            experiments.append(exp)
    local = next((exp["id"] for exp in experiments if exp["origin"] == "ollama" and not exp.get("diagnostics_only")), None)
    reference = next((exp["id"] for exp in experiments if exp["origin"] == "reference"), None)
    default = local or reference or next(iter(records), None)
    if ref_unavailable:
        data["reference_unavailable"] = list(dict.fromkeys(ref_unavailable))
    if local_v11 is not None:
        from psyforge.pf4.pf150_local import load_local_v11

        fresh = load_local_v11(local_v11)
        if fresh.get("status") != "NOT_STARTED":
            rendered = _local_records(fresh)
            if rendered:
                records[fresh["id"]] = rendered
                experiments.insert(0, fresh)
                if fresh.get("complete_triplets", 0):
                    default = fresh["id"]
                elif default is None:
                    default = fresh["id"]
        if not fresh.get("complete_triplets", 0):
            default = reference or default
            data["local_v11_warning"] = ("сохранённая запись не найдена" if fresh["status"] == "NOT_STARTED"
                                         else "нет полных троек (%s)" % fresh["status"])
    if default is None:
        raise ValueError("В индексе нет доступных сеансов REF или ответов Qwen" + (
            f"; отсутствуют или повреждены сцены REF: {', '.join(map(str, ref_unavailable))}" if ref_unavailable else ""
        ))
    data.update(records=records, experiments=experiments, default_experiment=default)
    if story_store is not None:
        from psyforge.pf4.pf150_story import StoryForkStore, build_story_experiment

        forks, warnings = StoryForkStore(story_store).list()
        story, story_records = build_story_experiment(forks)
        story["warnings"] = warnings
        experiments.append(story)
        records[story["id"]] = story_records
    return data


def write_packaged_index(path: Path) -> None:
    path.write_text(json.dumps({
        "schema": "pf4-index-v1", "run_id": "PF4/demo", "status": "REF_PACKAGED",
        "experiments": [{
            "id": "REF-packaged", "origin": "reference", "protocol_version": "REF-v1",
        }], "default_experiment": "REF-packaged", "warnings": ["Используется REF из поставки PF4"],
    }, ensure_ascii=False), encoding="utf-8")
