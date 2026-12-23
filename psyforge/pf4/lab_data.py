"""Read-only projection of a PF4 RUN for the Godot lab.

Experiments keep their index metadata. ``series`` describes the REF base/EVAL
weekly curves; ``episodes`` contains flat, seed/step/arm records, including
explicit gaps. Only ``scenes`` and non-null episode ``scene_ref`` values are
navigable; all paths are relative to the index's RUN directory.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PF4 import pilot
from psyforge.pf4.case_map import load_bundle
from psyforge.pf4.paths import PF4_ROOT
from psyforge.pf4.trials import LOCAL_ARMS as ARMS
from psyforge.pf4.trials import LOCAL_FRAMES_PER_ARM, LOCAL_TASKS, SCHEMA_EPISODE, frame_bounds

MOODS = ("ожидание", "тревога", "напряжение", "интерес", "удивление", "радость", "спокойствие")
LOCAL_STEPS = LOCAL_FRAMES_PER_ARM // 2


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite JSON number: {value}")
    return number


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _loads(text: str) -> Any:
    return json.loads(text, parse_float=_finite_float, parse_constant=_finite_float, object_pairs_hook=_unique)


def _obj(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _arr(value: Any) -> list:
    return value if isinstance(value, list) else []


def _count(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _first_count(*values: Any) -> int | None:
    return next((value for value in values if _count(value) is not None), None)


def _seeds(*groups: Any) -> list[int]:
    return list(dict.fromkeys(value for group in groups for value in _arr(group) if _count(value) is not None))


class _Run:
    def __init__(self, root: Path, warnings: list[str]):
        self.root = root
        self.warnings = warnings

    def path(self, ref: Any) -> Path | None:
        if not isinstance(ref, str) or not ref or any(c in ref for c in ("\\", ":", "\x00", "..")):
            self.warnings.append(f"Unsafe RUN path ignored: {ref!r}")
            return None
        relative = Path(ref)
        if relative.is_absolute() or not relative.parts:
            self.warnings.append(f"Unsafe RUN path ignored: {ref!r}")
            return None
        try:
            path = (self.root / relative).resolve()
            normalized = path.relative_to(self.root).as_posix()
            if normalized != "." and not any(c in normalized for c in ("\\", ":", "..")):
                return path
        except (OSError, RuntimeError, ValueError):
            pass
        self.warnings.append(f"Unsafe RUN path ignored: {ref!r}")
        return None

    def read(self, ref: Any) -> Any:
        path = self.path(ref)
        return self.read_path(path, ref) if path is not None else None

    def read_path(self, path: Path, label: str) -> Any:
        try:
            return _loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            self.warnings.append(f"Unreadable PF4 data {label}: {exc}")
            return None

    def artifact(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {key: self.artifact(ref) for key, ref in value.items()}
        if isinstance(value, list):
            return [self.artifact(ref) for ref in value]
        if value is None:
            return None
        path = self.path(value)
        return path.relative_to(self.root).as_posix() if path is not None and path.exists() else None


def _frame_valid(frame: Any, roles: list[str]) -> bool:
    frame = _obj(frame)
    line = frame.get("line")
    poses = _arr(frame.get("poses"))
    if frame.get("speaker") not in roles or not isinstance(line, str) or len(line) > 300 or len(poses) != 3:
        return False
    for pose in poses:
        if not isinstance(pose, list) or len(pose) != 4 or pose[3] not in MOODS:
            return False
        if any(type(n) not in (int, float) or not -limit <= n <= limit
               for n, limit in zip(pose[:3], (4.8, 3.5, 360))):
            return False
    return frame.get("action") is None or isinstance(frame["action"], str)


def _scene_info(data: Any, seed: int) -> tuple[list[str], int] | None:
    data = _obj(data)
    roles = _arr(data.get("roles"))
    if len(roles) != 3 or any(
        not isinstance(role, str) or not role.strip() or len(role) > 24 or "\n" in role
        or role in ("Клиент", "Психолог") for role in roles
    ) or len(set(roles)) != 3:
        return None
    if "seed" in data and _count(data["seed"]) != seed:
        return None
    branches = _obj(data.get("branches"))
    arms = [arm for arm in ARMS if arm in branches]
    frames = len(_arr(branches.get("A")))
    if "B" not in arms or not 2 <= frames <= 5000 or frames % 2:
        return None
    if not all(
        isinstance(branches[arm], list) and len(branches[arm]) == frames
        and all(_frame_valid(frame, roles) for frame in branches[arm])
        for arm in arms
    ):
        return None
    return arms, frames // 2


def _scenes(run: _Run, candidates: list[tuple[int, str]]) -> dict[tuple[int, str], dict]:
    scenes: dict[tuple[int, str], dict] = {}
    for seed, ref in dict.fromkeys(candidates):
        path = run.path(ref)
        if path is None:
            continue
        if path.suffix != ".json" or not path.is_file():
            if path.exists():
                run.warnings.append(f"Not a PF4 scene file: {ref}")
            continue
        info = _scene_info(run.read_path(path, ref), seed)
        if info is None:
            run.warnings.append(f"Invalid PF4 scene for seed {seed}: {ref}")
            continue
        arms, steps = info
        scenes[seed, ref] = {"seed": seed, "scene_ref": path.relative_to(run.root).as_posix(),
                             "arms": arms, "steps": steps}
    return scenes


def _episode(exp: dict, seed: int, step: int, arm: str, **fields: Any) -> dict:
    return {
        "schema": SCHEMA_EPISODE, "experiment_id": exp["id"], "origin": exp.get("origin"),
        "seed": seed, "arm": arm, "step": step,
        "event_id": None, "partner": None, "prompt_visible": None, "response_text": None,
        "action": None, "note": None, "valid": False, "missing_reason": "not_recorded",
        "key_after_response": None, "match": None, "memory_refs": [],
        **fields,
    }


def _reference(run: _Run, exp: dict, artifact_dir: str, packaged: bool) -> list[dict]:
    if packaged:
        summary = _obj(run.read_path(PF4_ROOT / "demo/summary.json", "packaged REF summary"))
    else:
        summary = _obj(run.read(f"{artifact_dir}/summary.json"))
    exp["metrics"] = summary

    strategies = [row for row in _arr(summary.get("strategies")) if isinstance(row, dict)]
    if strategies:
        exp["series"] = {
            "weeks": list(range(1, max(len(_arr(row.get("weekly"))) for row in strategies) + 1)),
            "arms": {"C": "control", "A": summary.get("a"), "B": summary.get("b")},
            "strategies": strategies, "worlds": _arr(summary.get("worlds")),
            "eval_n": summary.get("eval_n"), "world": "base", "split": "EVAL",
        }
    elif not exp.get("series"):
        run.warnings.append(f"{exp['id']}: REF weekly series unavailable")
    examples = _arr(summary.get("examples"))
    if not examples and not packaged:
        examples = _arr(run.read(f"{artifact_dir}/examples.json"))
    exp["seeds"] = _seeds(exp.get("seeds"), [_obj(example).get("seed") for example in examples])
    episodes = []
    for example in map(_obj, examples):
        seed = _count(example.get("seed"))
        if seed is None:
            continue
        for day in map(_obj, _arr(example.get("days"))):
            step = _count(day.get("week"))
            if not step:
                continue
            for arm in ARMS:
                decision = _obj(day.get(arm))
                recorded = isinstance(decision.get("line"), str) and isinstance(decision.get("action"), str)
                episodes.append(_episode(
                    exp, seed, step, arm, event_id=step - 1, partner="Собеседник", prompt_visible=day.get("event"),
                    cue=day.get("cue"), exercise=decision.get("exercise"), memory=decision.get("memory"),
                    response_text=decision["line"] if recorded else None,
                    action=decision["action"] if recorded else None, valid=recorded,
                    missing_reason=None if recorded else "not_recorded",
                    key_after_response=day.get("need") if recorded else None,
                    match=decision.get("ok") if recorded else None,
                ))
    return episodes


def _local_turns(run: _Run, ref: Any) -> dict[tuple[int, int, str], dict]:
    path = run.path(ref)
    if path is None:
        return {}
    try:
        # Decode rows separately so a torn multibyte character at EOF cannot
        # hide the completed turns in an interrupted journal.
        lines = path.read_bytes().split(b"\n")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        run.warnings.append(f"Unreadable LOCAL journal {ref}: {exc}")
        return {}
    turns = {}
    for line_no, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = _obj(_loads(line.decode("utf-8")))
            seed, step, arm = _count(row.get("seed")), _count(row.get("week")), row.get("arm")
            if seed is None or step not in range(1, LOCAL_STEPS + 1) or arm not in ARMS:
                raise ValueError("invalid turn key")
            key = (seed, step, arm)
            if key in turns:
                raise ValueError("duplicate turn key")
            turns[key] = row
        except ValueError as exc:
            run.warnings.append(f"{ref}:{line_no}: {exc}")
    return turns


def _local_response(row: dict) -> dict:
    response = _obj(row.get("response"))
    if "error" in row or not response:
        return {}
    step = _count(row.get("week"))
    if not step:
        return {}
    try:
        # Replay the original strict body validator; do not fix or infer any
        # content from failed turns. Archived rows lack the service envelope.
        raw = row["raw"] if "raw" in row else json.dumps(response, ensure_ascii=False)
        validated = pilot.validate({"done": True, "model": pilot.MODEL,
                                    "message": {"content": raw}}, step - 1)
    except (ValueError, KeyError, TypeError):
        return {}
    if validated != response:
        return {}
    match = row.get("match")
    return response if type(match) is int and match in (0, 1) else {}


def _legacy_note_issue(raw: str, step: int) -> str | None:
    """Isolate a visible content error; the archived transport envelope is unknown."""
    try:
        pilot.validate({"done": True, "model": pilot.MODEL, "message": {"content": raw}}, step - 1)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        if str(exc) != "empty or extra note":
            return None
        # The validator has already established the types and exact field set.
        data = _loads(raw)
        if not data["line"].strip():
            return "line_empty"
        return "note_missing" if step <= 4 else "note_extra"
    return None


def _local(run: _Run, exp: dict, *, rejection_diagnostics: bool) -> list[dict]:
    plan = _obj(run.read("local/plan.json"))
    progress = _obj(run.read("local/progress.json"))
    results = run.read("local/results.json")
    if not isinstance(results, list):
        results = exp.get("metrics")
    exp["metrics"] = results
    result_rows = [row for row in _arr(results) if isinstance(row, dict)]
    turns = _local_turns(run, "local/turns.jsonl")
    planned_seeds = _seeds(plan.get("seeds")) or _seeds(exp.get("seeds"))
    exp["seeds"] = _seeds(planned_seeds, [row.get("seed") for row in result_rows], [key[0] for key in turns])
    attempted = _first_count(progress.get("attempted"), progress.get("complete_seeds"),
                             len(result_rows) if isinstance(results, list) else None, exp.get("attempted"))
    valid = _first_count(progress.get("valid"), sum(row.get("valid") is True for row in result_rows)
                         if isinstance(results, list) else None, exp.get("valid"))
    failed = (attempted - valid if attempted is not None and valid is not None and attempted >= valid
              else _first_count(progress.get("failed"), exp.get("failed")))
    reserved = _first_count(progress.get("reserved"), exp.get("reserved"))
    if reserved is not None and reserved != len(turns):
        run.warnings.append(f"{exp['id']}: {reserved} reserved calls, {len(turns)} readable journal turns")
    exp.update(attempted=attempted, valid=valid, failed=failed)
    exp["counters"] = {
        "attempted": attempted, "valid": valid, "failed": failed, "reserved": reserved,
        "limit": _first_count(progress.get("limit"), plan.get("limit"), exp.get("limit")),
        "state": progress.get("state", exp.get("state")),
        "planned": len(planned_seeds) if planned_seeds else None, "logged": len(turns),
        "invalid_turns": sum(not _local_response(row) for row in turns.values()),
    }

    episodes = []
    for seed in exp["seeds"]:
        deck = _arr(_obj(plan.get("deck")).get(str(seed)))
        for step in range(1, LOCAL_STEPS + 1):
            for arm in ARMS:
                row = turns.get((seed, step, arm), {})
                response = _local_response(row)
                expected_event = _count(deck[step - 1]) if step <= len(deck) else None
                event_id = expected_event if expected_event is not None else _count(row.get("event_id"))
                partner, event, target = (
                    LOCAL_TASKS[event_id] if event_id is not None and event_id < len(LOCAL_TASKS)
                    else (None, None, None)
                )
                error = row.get("error")
                reason = "not_recorded" if not row else error if isinstance(error, str) and error else "invalid_response"
                if row and (_count(row.get("event_id")) != event_id or event is None):
                    response, reason = {}, "event_mismatch"
                if response and row.get("match") != int(response["action"] == target):
                    response, reason = {}, "score_mismatch"
                episode = _episode(
                    exp, seed, step, arm, event_id=event_id, partner=partner, prompt_visible=event,
                    response_text=response.get("line"), action=response.get("action"), note=response.get("note"),
                    valid=bool(response), missing_reason=None if response else reason,
                    key_after_response=target if response else None, match=row["match"] if response else None,
                    call=row.get("call"), elapsed=row.get("elapsed"), request_sha=row.get("request_sha"),
                )
                if rejection_diagnostics and not response and isinstance(row.get("raw"), str):
                    # The desktop shows this as literal diagnostic text, never as a replay response.
                    episode["raw"] = row["raw"]
                    if reason == "ValueError":
                        issue = _legacy_note_issue(row["raw"], step)
                        if issue is not None:
                            episode["legacy_content_issue"] = issue
                episodes.append(episode)
    return episodes


def _normalize_experiment(run: _Run, exp: dict, *, rejection_diagnostics: bool) -> None:
    exp["artifacts"] = _obj(run.artifact(_obj(exp.get("artifacts"))))
    native_episodes = [row for row in _arr(exp.get("episodes")) if isinstance(row, dict)]
    cached = [*_arr(exp.get("scenes")), *native_episodes] if exp.get("origin") == "fixture" else []
    candidates = [
        (row["seed"], row["scene_ref"])
        for row in cached if isinstance(row, dict)
        and _count(row.get("seed")) is not None and isinstance(row.get("scene_ref"), str)
    ]
    exp.setdefault("series", None)
    exp["seeds"] = _seeds(exp.get("seeds"))
    episodes: list[dict] = []
    if exp.get("origin") == "reference" and exp.get("protocol_version") == "REF-v1":
        packaged = exp["id"] == "REF-packaged"
        directory = "reference"
        episodes = _reference(run, exp, directory, packaged)
        if packaged:
            candidates = []  # Packaged recordings are outside RUN.
        else:
            candidates += [(seed, f"{directory}/scene-{seed}.json") for seed in exp["seeds"]]
    elif exp.get("origin") == "ollama" and exp.get("protocol_version") == "local-pilot-v1":
        episodes = _local(run, exp, rejection_diagnostics=rejection_diagnostics)
        directory = "local/report"
        candidates += [(seed, f"{directory}/scene-{seed}.json") for seed in exp["seeds"]]

    by_ref = _scenes(run, candidates)
    scenes = list({(scene["seed"], scene["scene_ref"]): scene for scene in by_ref.values()}.values())
    by_seed: dict[int, list[dict]] = {}
    for scene in scenes:
        by_seed.setdefault(scene["seed"], []).append(scene)
    # Index episode rows are a derived cache. They cannot confer provenance
    # on an answer or replace the protocol's journal/REF output.
    indexed = {(row["seed"], row["step"], row["arm"]): row for row in episodes}
    for row in native_episodes if exp.get("origin") == "fixture" else []:
        seed, step, arm = _count(row.get("seed")), _count(row.get("step")), row.get("arm")
        if seed is None or not step or arm not in ARMS:
            run.warnings.append(f"{exp['id']}: ignored invalid index episode key")
            continue
        key = (seed, step, arm)
        indexed[key] = {**indexed.get(key, _episode(exp, seed, step, arm)), **row,
                        "experiment_id": exp["id"], "origin": exp.get("origin")}
        if indexed[key].get("valid") is True and "missing_reason" not in row:
            indexed[key]["missing_reason"] = None
    exp["seeds"] = _seeds(exp["seeds"], list(by_seed), [key[0] for key in indexed])
    exp["scenes"] = scenes
    exp["episodes"] = []
    seed_order = {seed: i for i, seed in enumerate(exp["seeds"])}
    for seed, step, arm in sorted(indexed, key=lambda key: (seed_order[key[0]], key[1], ARMS.index(key[2]))):
        row = indexed[seed, step, arm]
        ref = row.get("scene_ref")
        choices = [by_ref.get((seed, ref))] if isinstance(ref, str) else by_seed.get(seed, [])
        scene_ref = next((scene["scene_ref"] for scene in choices
                          if scene and arm in scene["arms"] and step <= scene["steps"]), None)
        frame_from, frame_to = frame_bounds(step)
        row.update(scene_ref=scene_ref if row.get("valid") is True else None,
                   frame_from=frame_from, frame_to=frame_to)
        exp["episodes"].append(row)


def build_lab_data(index_path: Path, *, rejection_diagnostics: bool = False) -> dict[str, Any]:
    """Load a native ``pf4-index-v1`` and project it without writing any files.

    Invalid index headers are errors. Optional artifact failures become warnings;
    unavailable responses and counters remain null instead of becoming scores.
    Raw rejected content is opt-in for the local desktop's literal text view.
    """
    index_path = index_path.absolute()
    root = index_path.parent.resolve()
    if not index_path.resolve().is_relative_to(root):
        raise ValueError(f"PF4 index escapes RUN: {index_path}")
    index = _obj(_loads(index_path.read_text(encoding="utf-8")))
    return project_index(index, root, rejection_diagnostics=rejection_diagnostics)


def project_index(index: dict[str, Any], root: Path, *, rejection_diagnostics: bool = False) -> dict[str, Any]:
    """Project a stored or as-yet unpublished index against its source files."""
    if index.get("schema") != "pf4-index-v1":
        raise ValueError(f"Unsupported PF4 index schema: {index.get('schema')!r}")
    if not isinstance(index.get("experiments"), list):
        raise ValueError("PF4 index experiments must be an array")
    warnings = [warning for warning in _arr(index.get("warnings")) if isinstance(warning, str)]
    run = _Run(root, warnings)
    experiments = []
    ids = set()
    for exp in map(_obj, index["experiments"]):
        experiment_id = exp.get("id")
        if not isinstance(experiment_id, str) or not experiment_id or experiment_id in ids:
            warnings.append("Ignored PF4 index experiment with missing or duplicate id")
            continue
        ids.add(experiment_id)
        _normalize_experiment(run, exp, rejection_diagnostics=rejection_diagnostics)
        experiments.append(exp)
    bundle = load_bundle()
    default = index.get("default_experiment")
    if not isinstance(default, str) or default not in ids:
        default = next((exp["id"] for exp in experiments if exp["scenes"]),
                       experiments[0]["id"] if experiments else None)
    return {
        "schema": "pf4-lab-v1", "run_id": index.get("run_id", root.name), "status": index.get("status"),
        "roman": bundle.avatar, "published": bundle.entry, "observed": bundle.observed,
        "experiments": experiments, "default_experiment": default, "warnings": list(dict.fromkeys(warnings)),
    }
