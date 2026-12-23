"""Read-only projection of the PF150 LOCAL-v1.1 journal for the PF4 lab."""
from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

from PF4 import pilot
from psyforge.pf4.paths import ROOT
from psyforge.pf4.trials import SCHEMA_EPISODE, frame_bounds

DEFAULT_LOCAL_DIR = ROOT / "runs/pf150-current/local-v11"
EXPERIMENT_ID = "LOCAL-v1.1"
SEEDS = (48001, 48002)
ARMS = pilot.ARMS
STEPS = 8
CHECK_WEEKS = range(5, 9)
_CALL_FIELDS = ("seed", "arm", "week", "event_id", "attempt", "call", "request_sha")
_STATES = {"RUNNING", "COMPLETE", "PARTIAL", "PARTIAL_BUDGET", "CLOCK_STOP", "UNCERTAIN_DO_NOT_REPEAT"}
_HASH = re.compile(r"[0-9a-f]{64}")
_ATTEMPT_NAME = re.compile(r"([0-9]{3})\.json")
# Request reconstruction below is for this immutable shipped protocol, not
# arbitrary writers that label a journal v1.1.
_WRITER_SHA = "ce9ef18f585cf0ce9b422f8e75600b7c5f494f63784b66c5d17602f93e332749"


def _finite(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite JSON number {value}")
    return number


def _same(actual: Any, expected: Any) -> bool:
    """Compare JSON values without treating booleans as numbers."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(_same(actual[key], val) for key, val in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(_same(a, b) for a, b in zip(actual, expected))
    return actual == expected


class _Reader:
    def __init__(self, path: Path):
        self.path = path
        self.warnings: list[str] = []
        self.available: set[str] = set()
        self.invalid: set[str] = set()

    def warn(self, ref: str, reason: str) -> None:
        self.warnings.append(f"{EXPERIMENT_ID}/{ref}: {reason}")

    def read(self, ref: str, shape: type) -> Any:
        path = self.path / ref
        try:
            if path.is_symlink():
                raise ValueError("symbolic link refused")
            if path.exists() and not path.is_file():
                raise ValueError("expected a regular file")
            value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pilot.unique,
                               parse_float=_finite, parse_constant=_finite)
            if not isinstance(value, shape):
                raise ValueError(f"expected JSON {shape.__name__}")
        except FileNotFoundError:
            return None
        except (OSError, ValueError, RecursionError) as exc:
            self.invalid.add(ref)
            self.warn(ref, str(exc))
            return None
        self.available.add(ref)
        return value

    def attempts(self, cap: int) -> dict[int, str]:
        directory = self.path / "attempts"
        files = {}
        try:
            if directory.is_symlink():
                raise ValueError("symbolic link refused")
            for path in sorted(directory.iterdir()):
                # The writer uses random .tmp names for atomic replacements.
                if path.suffix != ".json":
                    continue
                match = _ATTEMPT_NAME.fullmatch(path.name)
                if not match or not 1 <= (call := int(match[1])) <= cap:
                    self.warn("attempts", f"unexpected attempt filename {path.name!r}")
                    continue
                files[call] = f"attempts/{path.name}"
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            self.invalid.add("attempts")
            self.warn("attempts", str(exc))
        return files


def _check_plan(plan: dict) -> int:
    expected = {
        "version": "v1.1", "seeds": list(SEEDS), "arms": list(ARMS), "model": pilot.MODEL,
        "deck": {str(seed): pilot.deck(seed) for seed in SEEDS}, "max_attempts": 2,
        "scoring": "weeks 5-8, complete triples only",
    }
    for key, value in expected.items():
        if not _same(plan.get(key), value):
            raise ValueError(f"unexpected {key}")
    previous, cap = plan.get("previous"), plan.get("cap")
    if type(previous) is not int or not 0 <= previous <= 72:
        raise ValueError("invalid previous reservation count")
    if type(cap) is not int or cap != min(72, pilot.LIMIT - previous):
        raise ValueError("invalid v1.1 cap")
    for key in ("previous_hash", "digest", "profile_sha", "code"):
        if not isinstance(plan.get(key), str) or not plan[key].strip():
            raise ValueError(f"missing {key}")
    if plan["code"] != _WRITER_SHA:
        raise ValueError("unrecognized v1.1 request writer")
    return cap


def _request_sha(profile: dict, ep: dict, history: list[dict], attempt: int) -> str:
    """Rebuild the hashed request using PF4 and the pinned v1.1 format delta."""
    t = ep["step"] - 1
    request = pilot.request(profile, ep["arm"], ep["seed"], t, ep["event_id"], history)
    request["format"] = deepcopy(request["format"])
    fields = request["format"]["properties"]
    fields["note"] = ({"type": "string", "minLength": 1, "maxLength": 160} if t < 4
                      else {"type": "string", "enum": [""]})
    fields["line"].update(minLength=1, maxLength=160)
    guide = ("Сейчас упражнение. Обязательно дай непустую короткую note до 100 символов." if t < 4
             else 'Сейчас проверка. Поле note должно быть ровно пустой строкой "".')
    request["messages"][0]["content"] += " " + guide
    if attempt == 2:
        request["messages"][0]["content"] += (
            " Исправь только формат. Требуется один объект из трёх полей action, line, note."
            " Не используй переносы внутри строк."
        )
    request["options"]["num_predict"] = 256
    return pilot.digest(request)


def _check_progress(progress: dict, plan: dict) -> int:
    if not all(_same(progress.get(key), plan[key]) for key in ("previous", "cap")):
        raise ValueError("budget differs from plan")
    reserved = progress.get("reserved")
    if type(reserved) is not int or not 0 <= reserved <= plan["cap"]:
        raise ValueError("invalid reserved count")
    state = progress.get("state")
    if not isinstance(state, str) or state not in _STATES:
        raise ValueError("unknown runner state")
    return reserved


def _episodes(plan: dict | None) -> dict[tuple[int, str, int], dict]:
    episodes = {}
    for seed in SEEDS:
        for step in range(1, STEPS + 1):
            event_id = plan["deck"][str(seed)][step - 1] if plan else None
            partner, prompt, _ = pilot.TASKS[event_id] if event_id is not None else (None, None, None)
            start, end = frame_bounds(step)
            for arm in ARMS:
                episodes[seed, arm, step] = dict(
                    schema=SCHEMA_EPISODE, experiment_id=EXPERIMENT_ID, origin="ollama",
                    seed=seed, arm=arm, step=step, event_id=event_id, partner=partner,
                    prompt_visible=prompt, response_text=None, action=None, note=None,
                    valid=False, status="missing", missing_reason="not_recorded" if plan else "plan_unavailable",
                    key_after_response=None, match=None, raw=None, call=None, request_sha=None,
                    elapsed=None, attempt_ref=None, attempts=[], memory_refs=[], scene_ref=None,
                    frame_from=start, frame_to=end,
                )
    return episodes


def _check_attempt(item: dict, ep: dict, call: int, attempt: int, expected_sha: str) -> dict | None:
    context = dict(seed=ep["seed"], arm=ep["arm"], week=ep["step"], event_id=ep["event_id"],
                   attempt=attempt, call=call)
    if not all(_same(item.get(key), value) for key, value in context.items()):
        raise ValueError(f"call context differs from plan: expected {context}")
    sha = item.get("request_sha")
    if not isinstance(sha, str) or not _HASH.fullmatch(sha):
        raise ValueError("invalid request_sha")
    if sha != expected_sha:
        raise ValueError("request_sha does not match reconstructed branch history")
    state = item.get("state")
    if state == "reserved":
        if any(key in item for key in ("raw", "response", "model", "done", "done_reason", "reason")):
            raise ValueError("reserved call contains completed response fields")
        if "transport_error" in item and not isinstance(item["transport_error"], str):
            raise ValueError("invalid transport_error")
        return None
    if state not in ("accepted", "rejected") or "transport_error" in item:
        raise ValueError("invalid attempt state")
    elapsed = item.get("elapsed")
    if type(elapsed) not in (int, float) or elapsed < 0:
        raise ValueError("missing or invalid elapsed time")
    if not {"raw", "model", "done", "done_reason"} <= item.keys():
        raise ValueError("missing service response metadata")
    try:
        parsed = pilot.validate(dict(model=item["model"], done=item["done"], done_reason=item["done_reason"],
                                    message={"content": item["raw"]}), ep["step"] - 1)
        # A reply that cannot be serialized as UTF-8 could not have been
        # published by the runner as an accepted response.
        parsed["line"].encode("utf-8")
        parsed["note"].encode("utf-8")
    except (ValueError, KeyError, TypeError, RecursionError):
        if state != "rejected":
            raise ValueError("accepted attempt fails the original response validator") from None
        if not isinstance(item.get("reason"), str) or not item["reason"] or "response" in item:
            raise ValueError("invalid rejection record") from None
        return None
    if state != "accepted" or not _same(item.get("response"), parsed) or "reason" in item:
        raise ValueError("stored response/state disagrees with the original validator")
    return parsed


def _turn(item: dict, ep: dict) -> dict:
    row = {key: item[key] for key in _CALL_FIELDS}
    row.update(partner=ep["partner"], event=ep["prompt_visible"], raw=item["raw"], match=ep["match"])
    if ep["valid"]:
        row["response"] = item["response"]
    else:
        row["error"] = item["reason"]
    return row


class _Replay:
    def __init__(self, reader: _Reader, files: dict[int, str], progress: dict, episodes: dict, profile: dict):
        self.reader, self.files, self.progress, self.episodes = reader, files, progress, episodes
        self.seen = 0
        self.logged = 0
        self.rejected = 0
        self.uncertain = False
        self.turns: list[dict] = []
        self.groups: list[dict] = []
        self.profile = profile

    def _apply(self, ep: dict, attempt: int, history: list[dict]) -> str:
        """Return the chronological result for one expected (re)attempt."""
        call = self.seen + 1
        ref = self.files.get(call)
        if ref is None:
            if self.progress.get("reserved", 0) >= call or any(n > call for n in self.files):
                self.reader.warn(f"attempts/{call:03}.json", "missing reserved attempt; subsequent calls not replayed")
                ep.update(status="uncertain", missing_reason="missing_reserved_attempt")
                self.uncertain = True
            elif "attempts" in self.reader.invalid or "progress.json" in self.reader.invalid:
                ep.update(status="uncertain", missing_reason="unreadable_journal")
                self.uncertain = True
            return "stop"
        item = self.reader.read(ref, dict)
        try:
            if item is None:
                raise ValueError("unreadable attempt")
            response = _check_attempt(item, ep, call, attempt, _request_sha(self.profile, ep, history, attempt))
        except ValueError as exc:
            self.reader.warn(ref, str(exc))
            ep.update(status="uncertain", missing_reason="invalid_attempt", attempt_ref=ref)
            self.uncertain = True
            return "stop"
        self.seen = call
        state = item["state"]
        ep["attempts"].append({**item, "attempt_ref": ref})
        ep.update(call=call, raw=item.get("raw"), request_sha=item["request_sha"],
                  elapsed=item.get("elapsed"), attempt_ref=ref)
        if state == "reserved":
            pending = ("transport_error" not in item and "progress.json" not in self.reader.invalid
                       and self.progress.get("state") in (None, "RUNNING")
                       and self.progress.get("reserved", 0) <= call and not any(n > call for n in self.files))
            ep.update(status="pending" if pending else "uncertain",
                      missing_reason=("reserved_no_response_yet" if pending else
                                      item.get("transport_error") or "reserved_outcome_unknown"))
            self.uncertain = not pending
            return "stop"
        self.logged += 1
        if state == "rejected":
            self.rejected += 1
            ep.update(status="rejected", missing_reason=item["reason"])
            if attempt == 2:
                self.turns.append(_turn(item, ep))
            return "rejected"
        assert response is not None
        target = pilot.TASKS[ep["event_id"]][2]
        ep.update(valid=True, status="valid", missing_reason=None, response_text=response["line"],
                  note=response["note"], action=response["action"], key_after_response=target,
                  match=int(response["action"] == target))
        history.append({"event": ep["prompt_visible"], "line": ep["response_text"], "note": ep["note"]})
        self.turns.append(_turn(item, ep))
        return "accepted"

    def run(self) -> None:
        for i, seed in enumerate(SEEDS):
            scores = {}
            for arm in ARMS[i:] + ARMS[:i]:
                hits = 0
                history: list[dict] = []
                for step in range(1, STEPS + 1):
                    ep = self.episodes[seed, arm, step]
                    result = self._apply(ep, 1, history)
                    if result == "rejected":
                        result = self._apply(ep, 2, history)
                    if result == "stop":
                        return
                    if result == "rejected":
                        for blocked in range(step + 1, STEPS + 1):
                            self.episodes[seed, arm, blocked]["missing_reason"] = "branch_ended_after_rejection"
                        scores[arm] = None
                        break
                    if step in CHECK_WEEKS:
                        hits += ep["match"]
                else:
                    scores[arm] = hits / len(CHECK_WEEKS)
            self.groups.append(dict(seed=seed, valid=None not in scores.values(), scores=scores))
        if any(call > self.seen for call in self.files) or self.progress.get("reserved", 0) > self.seen:
            self.reader.warn("attempts", "reservations remain beyond the final scheduled turn")
            self.uncertain = True


def _audit(reader: _Reader, ref: str, logged: list | None, expected: list[dict]) -> None:
    if logged is None:
        return
    # These are downstream caches. Their atomic snapshots may lag the attempts.
    # Compare ordered prefixes; never substitute their contents for an attempt.
    for i, actual in enumerate(logged):
        if i >= len(expected) or not _same(actual, expected[i]):
            reader.warn(ref, f"row {i + 1} disagrees with the replayed attempt journal")
            return


def _comparison(episodes: dict[tuple[int, str, int], dict]) -> dict:
    complete = [seed for seed in SEEDS if all(
        episodes[seed, arm, step]["valid"] for arm in ARMS for step in range(1, STEPS + 1)
    )]
    denominator = len(complete) * len(CHECK_WEEKS)
    hits = {arm: sum(episodes[seed, arm, step]["match"] for seed in complete for step in CHECK_WEEKS)
            for arm in ARMS}
    weekly = {arm: [
        sum(episodes[seed, arm, step]["match"] for seed in complete) / len(complete)
        if complete and step in CHECK_WEEKS else None for step in range(1, STEPS + 1)
    ] for arm in ARMS}
    scores = [dict(seed=seed, valid=seed in complete, scores={
        arm: sum(episodes[seed, arm, step]["match"] for step in CHECK_WEEKS) / len(CHECK_WEEKS)
        if seed in complete else None for arm in ARMS
    }) for seed in SEEDS]
    return dict(complete_triplets=len(complete), complete_seeds=complete, weekly=weekly, metrics=scores,
                delta_ba=100 * (hits["B"] - hits["A"]) / denominator if denominator else None,
                comparison=dict(weeks=list(CHECK_WEEKS), matches=hits, denominator=denominator,
                                human_evaluation=None))


def load_local_v11(path: Path | None = None) -> dict[str, Any]:
    """Project a v1.1 directory into an experiment accepted by ``_local_records``.

    Defaults to ``runs/pf150-current/local-v11``. Returns all 48 planned slots
    even when absent: each episode's ``status`` is valid, rejected, pending,
    missing, or uncertain. Only a strictly replayed attempt may add a reply;
    ``turns.json`` and ``results.json`` are corroborating, laggable caches, and
    discrepancies appear in ``warnings``. ``raw`` and ``attempts`` are stored
    artifacts, not generated fallbacks. Request hashes are recomputed offline,
    including branch history and format-only retries. ``comparison`` uses weeks 5–8 of
    complete triples only. Paths in episodes are relative to the pilot
    directory. No files are created or changed and no network calls are made.
    """
    directory = Path(path) if path is not None else DEFAULT_LOCAL_DIR
    reader = _Reader(directory)
    unsafe_directory = any(parent.is_symlink() for parent in (directory.absolute(), *directory.absolute().parents))
    if unsafe_directory:
        reader.warn(".", "symbolic link in LOCAL directory path")
    plan = reader.read("plan.json", dict) if not unsafe_directory else None
    state, cap, reserved = ("INVALID_PLAN" if unsafe_directory or "plan.json" in reader.invalid
                            else "NOT_STARTED"), None, None
    progress: dict = {}
    files: dict[int, str] = {}
    turns, results = None, None
    profile = {}
    if plan is not None:
        try:
            cap = _check_plan(plan)
            profile = pilot.load_profile()
            if pilot.digest(profile) != plan["profile_sha"]:
                raise ValueError("profile hash does not match the journal plan")
        except (OSError, ValueError, KeyError) as exc:
            reader.warn("plan.json", str(exc))
            plan, state = None, "INVALID_PLAN"
    if plan is not None and cap is not None:
        state = "PLAN_READY"
        candidate = reader.read("progress.json", dict)
        if candidate is not None:
            try:
                reserved = _check_progress(candidate, plan)
                progress = candidate
                state = progress["state"]
            except ValueError as exc:
                reader.invalid.add("progress.json")
                reader.warn("progress.json", str(exc))
        if "progress.json" in reader.invalid:
            state = "UNVERIFIED_PROGRESS"
        turns = reader.read("turns.json", list)
        results = reader.read("results.json", list)
        files = reader.attempts(cap)
    elif not unsafe_directory and state == "NOT_STARTED" and any(
        (directory / ref).exists() or (directory / ref).is_symlink()
        for ref in ("attempts", "progress.json", "turns.json", "results.json")
    ):
        state = "INVALID_PLAN"
        reader.warn("plan.json", "missing plan; orphaned artifacts are not replayed")

    episodes = _episodes(plan)
    replay = _Replay(reader, files, progress, episodes, profile)
    if plan is not None:
        replay.run()
        _audit(reader, "turns.json", turns, replay.turns)
        _audit(reader, "results.json", results, replay.groups)
        if reserved is not None or not replay.uncertain or replay.seen:
            reserved = max(reserved or 0, replay.seen)
        if state in ("PLAN_READY", "RUNNING") and not replay.uncertain and len(replay.groups) < len(SEEDS):
            for ep in episodes.values():
                if ep["missing_reason"] == "not_recorded":
                    ep.update(status="pending", missing_reason="awaiting_turn")
        if state == "COMPLETE" and (replay.uncertain or not all(
            ep["valid"] for ep in episodes.values()
        )):
            reader.warn("progress.json", "COMPLETE is not supported by the replayed attempts")
            state = "UNVERIFIED_COMPLETE"
        if replay.uncertain and state in ("RUNNING", "PLAN_READY"):
            state = "UNVERIFIED_PROGRESS"
    comparison = _comparison(episodes)
    accepted = sum(ep["valid"] for ep in episodes.values())
    return dict(
        id=EXPERIMENT_ID, origin="ollama", protocol_version="local-pilot-v1.1", seeds=list(SEEDS),
        status=state, episodes=list(episodes.values()), scenes=[], series=None,
        warnings=reader.warnings, scored_weeks=list(CHECK_WEEKS), reserved=reserved,
        valid_calls=accepted, invalid_calls=replay.rejected,
        unlogged_calls=max(0, reserved - replay.logged) if reserved is not None else None,
        counters=dict(state=state, reserved=reserved, previous=plan["previous"] if plan else None,
                      limit=cap, planned=len(SEEDS), logged=replay.logged, invalid_turns=replay.rejected,
                      accepted=accepted, attempted=len(replay.groups), valid=comparison["complete_triplets"],
                      rejected_turns=sum(ep["status"] == "rejected" for ep in episodes.values())),
        **comparison,
    )
