"""Durable PF5 LOCAL reservation journal and server-independent replay."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import http.client
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import dialogue as d

OLD = Path("runs/pf4-20261213-182300/local")
V11 = Path("runs/pf150-current/local-v11")
LIMIT = 96
PILOT_LIMIT = 24
PAIR_SLOTS = 10
RETRY_LIMIT = 4
MAX_HTTP_BODY = 128_000
ATTEMPT_NAME = re.compile(r"[0-9]{3}\.json")
HASH = re.compile(r"[0-9a-f]{64}")
HARD_ERRORS = frozenset({"schema_unsupported", "context_limit", "invalid_envelope", "http_rejected"})
TOKEN_FIELDS = ("prompt_eval_count", "eval_count")
Transport = Callable[[str, dict | None], Any]


class EvidenceError(ValueError):
    """Unverified input, changed plan, or damaged evidence."""


class ServiceRejected(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason if reason in HARD_ERRORS else "http_rejected"
        super().__init__(self.reason)


def _require(test: bool, message: str) -> None:
    if not test:
        raise EvidenceError(message)


def _hash(value: Any) -> bool:
    return isinstance(value, str) and HASH.fullmatch(value) is not None


def _equal(left: Any, right: Any) -> bool:
    # Canonical equality distinguishes booleans from integers.
    return d.canonical(left) == d.canonical(right)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _time(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value).utcoffset() == timezone.utc.utcoffset(None)
    except ValueError:
        return False


def _safe(path: Path) -> Path:
    path = Path(path).absolute()
    _require(".." not in path.parts, f"parent traversal refused: {path}")
    _require(not any(part.is_symlink() for part in (path, *path.parents)), f"symbolic link refused: {path}")
    return path


def _read(path: Path) -> dict:
    path = _safe(path)
    _require(path.is_file(), f"missing or non-regular file: {path}")
    value = d.parse_json(path.read_bytes())
    _require(isinstance(value, dict), f"expected JSON object: {path}")
    return value


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path: Path, value: Any, *, exclusive: bool = False) -> None:
    path = _safe(path)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as handle:
            temp = Path(handle.name)
            handle.write(d.canonical(value) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        if exclusive:
            os.link(temp, path)
        else:
            os.replace(temp, path)
        _fsync_dir(path.parent)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


@contextmanager
def _lock(out: Path):
    out = _safe(out)
    out.mkdir(parents=True, exist_ok=True)
    _fsync_dir(out.parent)
    fd = os.open(out / "runner.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        _require(os.path.isfile(out / "runner.lock"), "runner.lock is not a regular file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise EvidenceError("another PF5 LOCAL operator holds runner.lock") from None
        yield
    finally:
        os.close(fd)


@contextmanager
def _read_lock(out: Path):
    """Avoid reading a half-written snapshot; never create a file during verification."""
    path = _safe(out / "runner.lock")
    if not path.exists():
        yield
        return
    _require(path.is_file(), "runner.lock is not a regular file")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            raise EvidenceError("the operator is still writing this LOCAL journal") from None
        yield
    finally:
        os.close(fd)


def _legacy_digest(value: Any) -> str:
    # PF4 used the default JSON separators; preserve its original hash algorithm.
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _refs(directory: Path) -> list[Path]:
    directory = _safe(directory)
    if not directory.exists():
        return []
    _require(directory.is_dir(), f"invalid attempts directory: {directory}")
    paths = sorted(path for path in directory.iterdir() if path.suffix == ".json")
    for index, path in enumerate(paths, 1):
        _require(ATTEMPT_NAME.fullmatch(path.name) is not None and path.name == f"{index:03}.json",
                 f"missing, misnumbered or unexpected attempt: {path}")
    return paths


def _archive(root: Path, ref: Path) -> tuple[dict, str, dict]:
    directory = _safe(root / ref)
    progress = _read(directory / "progress.json")
    reserved = progress.get("reserved")
    _require(type(reserved) is int and 0 <= reserved <= LIMIT, f"{ref}: invalid reserved counter")
    plan = _read(directory / "plan.json")
    old_hash = ""
    if (directory / "turns.jsonl").exists():
        _require(plan.get("version") == "local-pilot-v1" and progress.get("limit") == LIMIT,
                 f"{ref}: unrecognized original LOCAL plan")
        path = _safe(directory / "turns.jsonl")
        _require(path.is_file(), f"{ref}: invalid original turns")
        rows = [d.parse_json(line) for line in path.read_bytes().splitlines() if line.strip()]
        old_hash = _legacy_digest([progress, rows])
    else:
        _require(plan.get("version") == "v1.1", f"{ref}: unknown LOCAL journal format")
        previous, cap = plan.get("previous"), plan.get("cap")
        _require(type(previous) is int and 0 <= previous <= LIMIT and type(cap) is int and
                 cap == min(72, LIMIT - previous) and progress.get("previous") == previous and
                 progress.get("cap") == cap and reserved <= cap, f"{ref}: inconsistent archived budget")
        rows = [_read(path) for path in _refs(directory / "attempts")]
        _require(_hash(plan.get("previous_hash")), f"{ref}: missing prior hash")
        _require(all(row.get("state") in {"reserved", "accepted", "rejected"} for row in rows),
                 f"{ref}: unknown archived attempt state")
    _require(len(rows) == reserved, f"{ref}: reserved counter does not match source attempts")
    _require(all(isinstance(row, dict) and type(row.get("call")) is int and row["call"] == index
                 and _hash(row.get("request_sha")) for index, row in enumerate(rows, 1)),
             f"{ref}: invalid archived call identifiers or request hashes")
    return {
        "path": ref.as_posix(), "reserved": reserved,
        "evidence_sha256": d.digest({"plan": plan, "progress": progress, "attempts": rows}),
        # A re-export of the same original reservations is not new spending.
        "reservation_set_sha256": d.digest({"plan": plan, "attempts": rows}),
    }, old_hash, plan


def audit_prior(root: Path = d.ROOT, out: Path = d.DEFAULT_OUT) -> dict:
    """Check original reservation records, never counts from replay/result exports."""
    root, out = _safe(root), _safe(out)
    old, legacy_hash, _ = _archive(root, OLD)
    v11, _, v11_plan = _archive(root, V11)
    _require(v11_plan.get("previous_hash") == legacy_hash and v11_plan.get("previous") >= old["reserved"],
             "v1.1 plan cannot be linked to the original LOCAL archive")
    archives = [old, v11]
    seen = {old["reservation_set_sha256"], v11["reservation_set_sha256"]}
    current_plan_path = _safe(out / "plan.json")
    current_plan_hash = _read(current_plan_path).get("plan_sha256") if current_plan_path.exists() else None
    seen_pf5_plans = {current_plan_hash} if _hash(current_plan_hash) else set()
    retrospectives = []
    for run in sorted(_safe(root / "runs").iterdir()):
        if run.is_symlink() or not run.is_dir():
            continue
        for path in sorted(run.iterdir()):
            if not (path.name in {"local", "local-s01"} or re.fullmatch(r"local-v[0-9][0-9.]*", path.name)):
                continue
            ref = path.relative_to(root)
            if path == out or ref in (OLD, V11):
                continue
            _safe(path)
            if not path.is_dir() or not any((path / name).exists() for name in ("progress.json", "plan.json", "attempts", "turns.jsonl")):
                continue
            if path.name == "local-s01":
                plan = _read(path / "plan.json")
                if plan.get("origin") == d.SYNTHETIC:
                    continue
                _require(plan.get("origin") == d.PRODUCTION, f"{ref}: unknown pilot origin")
                _require(plan.get("plan_sha256") == _plan_hash(plan), f"{ref}: invalid archived plan hash")
                if plan["plan_sha256"] in seen_pf5_plans:
                    continue
                with _read_lock(path):
                    _, records = _load_journal(path, plan)
                    _replay(plan, records)   # Additional spending requires verifiable original reservations.
                seen_pf5_plans.add(plan["plan_sha256"])
                archived = {"path": ref.as_posix(), "reserved": len(records),
                            "evidence_sha256": d.digest({"plan": plan, "attempts": records}),
                            "reservation_set_sha256": d.digest([row["reservation_sha256"] for row in records])}
            else:
                archived, _, other_plan = _archive(root, ref)
                if other_plan.get("version") == "local-pilot-v1":
                    retrospectives.append(archived)
            identity = archived["reservation_set_sha256"]
            if identity not in seen:
                archives.append(archived)
                seen.add(identity)
    counted_pre_v11 = old["reserved"] + sum(
        row["reserved"] for row in archives[2:] if row in retrospectives
    )
    _require(v11_plan["previous"] <= counted_pre_v11,
             "v1.1 reported earlier reservations for which no original journal was found")
    prior = sum(row["reserved"] for row in archives)
    return {"prior": prior, "cap": max(0, min(PILOT_LIMIT, LIMIT - prior)), "archives": archives}


def _plan_hash(plan: dict) -> str:
    return d.digest({key: value for key, value in plan.items() if key != "plan_sha256"})


def _author(root: Path) -> dict:
    return d.author_inputs(_read(root / d.WORKSHOP))


def _plan(author: dict, prior: dict, model_digest: str, origin: str, created: str) -> dict:
    template = d.protocol_template()
    plan = {
        "version": d.PROTOCOL, "origin": origin, "created_at": created, "chapter": "S01",
        "model": d.MODEL, "model_digest": model_digest, "endpoint": d.ENDPOINT,
        "engine_sha256": {"dialogue.py": hashlib.sha256(Path(d.__file__).read_bytes()).hexdigest(),
                          "evidence.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
        "author": author, "profile_sha256": d.digest({"profile": author["profile"], "request": author["request"]}),
        "author_sha256": d.digest(author), "template": template, "template_sha256": d.digest(template),
        "schedule": [{"seed": seed, "conditions": list(conditions), "scene": d.scene_for(seed, author)}
                     for seed, conditions in d.ORDER],
        "budget": {**prior, "line_limit": LIMIT, "pilot_limit": PILOT_LIMIT,
                   "minimum_new_pair": PAIR_SLOTS, "global_retries": RETRY_LIMIT},
        "rules": {
            "request_seed": "10 * seed + fixed slot number, both conditions and retries",
            "w1_staging_source": "authored_protocol",
            "slot_3": "hear_role only; no_role skips_by_choice",
            "finish": "ends the meeting; later W2 remains independent unless participation explicitly stops",
            "withdrawal": "pause or explicit first-person termination of all participation; suppress subsequent slots including W2",
            "transport_uncertainty": "spend each reserve and stop without retry",
            "retry": "once per slot for format only, at most four overall and protect remaining current pair slots",
            "human_review": "UNREVIEWED; public wording and any text/action or spatial mismatch await independent review",
            "analysis": {"Y": "contact=1; wait=0; otherwise null",
                         "delta_pp": "100 * mean(B-A) across seeds with both measurements",
                         "Q": "accepted responses / reserved attempts",
                         "P": "complete terminal pairs / planned pairs",
                         "G": "W2 requests received / W2 requests sent",
                         "empty_denominator": None},
        },
    }
    return {**plan, "plan_sha256": _plan_hash(plan)}


def _check_plan(plan: dict, author: dict, prior: dict, origin: str | None = None) -> None:
    _require(plan.get("origin") in (d.PRODUCTION, d.SYNTHETIC) and (origin is None or plan["origin"] == origin),
             "plan origin is not allowed for this operator")
    _require(_hash(plan.get("model_digest")) and _time(plan.get("created_at")), "invalid model digest or plan creation time")
    expected = _plan(author, prior, plan["model_digest"], plan["origin"], plan["created_at"])
    _require(_equal(plan, expected), "plan, author inputs, prompt template, or prior accounting changed")


def _ledger(plan: dict, records: list[dict]) -> dict:
    return {"plan_sha256": plan["plan_sha256"], "reserved": len(records),
            "chain": [{"reservation_sha256": row["reservation_sha256"], "result_sha256": row["result_sha256"]}
                      for row in records]}


def _load_journal(out: Path, plan: dict) -> tuple[dict, list[dict]]:
    attempts, progress = _safe(out / "attempts"), _safe(out / "progress.json")
    if not progress.exists():
        _require(not attempts.exists() and not (out / "events.json").exists(), "missing progress journal")
        return _ledger(plan, []), []
    checkpoint = _read(progress)
    _require(checkpoint.keys() == {"plan_sha256", "reserved", "chain"}
             and checkpoint.get("plan_sha256") == plan["plan_sha256"], "progress does not match the plan")
    recorded, chain = checkpoint["reserved"], checkpoint["chain"]
    _require(type(recorded) is int and isinstance(chain, list) and len(chain) == recorded,
             "invalid reservation checkpoint")
    records = [_read(path) for path in _refs(attempts)]
    _require(0 <= recorded <= len(records) <= min(recorded + 1, plan["budget"]["cap"]), "missing or excess reservation")
    for index, row in enumerate(records):
        _require(row.keys() == {"reservation", "reservation_sha256", "result", "result_sha256"},
                 f"invalid attempt shape at call {index + 1}")
        _require(isinstance(row["reservation"], dict) and row["reservation_sha256"] == d.digest(row["reservation"]),
                 f"reservation hash mismatch at call {index + 1}")
        result = row["result"]
        _require(row["result_sha256"] == (d.digest(result) if result is not None else None),
                 f"result hash mismatch at call {index + 1}")
        if index < recorded:
            expected = {"reservation_sha256": row["reservation_sha256"],
                        "result_sha256": row["result_sha256"]}
            # A crash can happen between the final atomic result and its checkpoint.
            if index == len(records) - 1 and isinstance(chain[index], dict) and chain[index].get("result_sha256") is None:
                expected["result_sha256"] = None
            _require(_equal(chain[index], expected), f"reservation checkpoint mismatch at call {index + 1}")
        else:
            _require(result is None, "result exists without a pre-send checkpoint")
    return checkpoint, records


def _judge(service: dict, slot: int) -> dict:
    kind = service.get("kind")
    if kind == "uncertain":
        _require(service == {"kind": "uncertain", "reason": "transport_outcome_unconfirmed"}, "invalid transport evidence")
        return {"status": "UNKNOWN", "reason": service["reason"], "reply": None}
    if kind == "rejected":
        _require(service.keys() == {"kind", "reason"} and service["reason"] in HARD_ERRORS, "invalid rejection evidence")
        return {"status": "STOP", "reason": service["reason"], "reply": None}
    keys = {"kind", "raw", "done", "done_reason", "model", "message_role", "hidden_output", "tool_output", *TOKEN_FIELDS}
    _require(kind == "response" and service.keys() == keys, "invalid server response evidence")
    _require(type(service["hidden_output"]) is bool and type(service["tool_output"]) is bool
             and type(service["done"]) in (bool, type(None))
             and all(service[key] is None or (type(service[key]) is int and service[key] >= 0) for key in TOKEN_FIELDS)
             and all(service[key] is None or (isinstance(service[key], str) and len(service[key]) <= 128 and
                                              d.public_content(service[key]) == service[key])
                     for key in ("done_reason", "model", "message_role"))
             and d.public_content(service["raw"]) == service["raw"]
             and (not service["hidden_output"] or service["raw"] is None), "invalid or private response metadata")
    reason = None
    if service["model"] != d.MODEL:
        reason = "wrong_model"
    elif service["hidden_output"]:
        reason = "hidden_reasoning_not_allowed"
    elif service["tool_output"] or service["message_role"] != "assistant":
        reason = "unexpected_message_type"
    elif (service["prompt_eval_count"] or 0) >= d.OPTIONS["num_ctx"] - d.OPTIONS["num_predict"]:
        reason = "context_limit"
    if reason:
        return {"status": "STOP", "reason": reason, "reply": None}
    if service["done"] is not True or service["done_reason"] != "stop":
        return {"status": "FORMAT_ERROR", "reason": "incomplete_or_truncated_response", "reply": None}
    try:
        reply = d.validate_reply(service["raw"], slot)
    except d.InvalidReply as exc:
        return {"status": "FORMAT_ERROR", "reason": str(exc), "reply": None}
    return {"status": "ACCEPTED", "reason": None, "reply": reply}


def _project(response: Any) -> dict:
    if not isinstance(response, dict) or not isinstance(response.get("message"), dict):
        return {"kind": "rejected", "reason": "invalid_envelope"}
    message = response["message"]
    raw = message.get("content")
    visible = d.public_content(raw)
    hidden = (
        any(bool(container.get(key)) for container in (response, message) for key in ("thinking", "reasoning", "analysis", "reasoning_content"))
        or (isinstance(raw, str) and visible is None and d.has_reasoning_marker(raw))
    )

    def short(value: Any) -> str | None:
        return d.public_content(value) if isinstance(value, str) and len(value) <= 128 else None

    return {
        "kind": "response", "raw": None if hidden else visible,
        "done": response.get("done") if type(response.get("done")) is bool else None,
        "done_reason": short(response.get("done_reason")), "model": short(response.get("model")),
        "message_role": short(message.get("role")), "hidden_output": hidden, "tool_output": bool(message.get("tool_calls")),
        **{key: response.get(key) if type(response.get(key)) is int and response[key] >= 0 else None for key in TOKEN_FIELDS},
    }


def _local_http(path: str, request: dict | None) -> Any:
    if (path, request is None) not in {("/api/tags", True), ("/api/chat", False)}:
        raise ValueError("PF5 permits only exact local tags and chat endpoints")
    # http.client connects directly and neither reads proxy env vars nor follows redirects.
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=60)
    try:
        conn.request("GET" if request is None else "POST", path,
                     body=None if request is None else d.canonical(request),
                     headers={} if request is None else {"Content-Type": "application/json"})
        response = conn.getresponse()
        body = response.read(MAX_HTTP_BODY + 1)
        if response.status != 200:
            diagnostic = body.lower()
            if response.status in (400, 413, 422) and any(word in diagnostic for word in (b"context", b"truncat", b"too many tokens")):
                raise ServiceRejected("context_limit")
            if response.status in (400, 422) and any(word in diagnostic for word in (b"format", b"schema", b"grammar", b"think")):
                raise ServiceRejected("schema_unsupported")
            if 300 <= response.status < 500:
                raise ServiceRejected("http_rejected")
            raise OSError("ambiguous local server transport")
        if len(body) > MAX_HTTP_BODY:
            raise ServiceRejected("invalid_envelope")
        try:
            return d.parse_json(body)
        except (ValueError, RecursionError):
            raise ServiceRejected("invalid_envelope") from None
    finally:
        conn.close()


def _model(transport: Transport) -> str:
    try:
        payload = transport("/api/tags", None)
    except Exception:
        raise EvidenceError("local model metadata is unavailable at the exact endpoint") from None
    rows = payload.get("models") if isinstance(payload, dict) else None
    _require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows), "invalid local model metadata")
    matches = [row for row in rows if row.get("name") == d.MODEL]
    _require(len(matches) == 1 and matches[0].get("model", d.MODEL) == d.MODEL
             and not any(matches[0].get(key) for key in ("remote_model", "remote_host", "remote"))
             and _hash(matches[0].get("digest")), "the exact local model tag and digest cannot be confirmed")
    return matches[0]["digest"]


@dataclass(frozen=True)
class Candidate:
    seed: int
    condition: str
    slot: int
    number: int
    retry: int
    request: dict
    visible_refs: list[str]
    prior_attempt_sha256: str | None
    branch_event_sha256: str

    @property
    def ref(self) -> str:
        return f"attempts/{self.number:03}.json"

    def reserve(self, plan: dict, reserved_at: str) -> dict:
        return {
            "call_id": self.number, "seed": self.seed, "condition": self.condition, "slot": self.slot,
            "role": d.ROLES[self.slot], "attempt": self.retry, "reserved_at": reserved_at,
            "model_digest": plan["model_digest"], "plan_sha256": plan["plan_sha256"],
            "request_sha256": d.digest(self.request), "visible_refs": self.visible_refs,
            "prior_attempt_sha256": self.prior_attempt_sha256, "branch_event_sha256": self.branch_event_sha256,
        }


def _decision(record: dict, candidate: Candidate, plan: dict) -> dict:
    reservation, result = record["reservation"], record["result"]
    _require(_time(reservation.get("reserved_at")) and _equal(reservation, candidate.reserve(plan, reservation["reserved_at"])),
             f"{candidate.ref}: reconstructed request, history, order, or metadata does not match")
    if result is None:
        return {"status": "UNKNOWN", "reason": "reserved_without_result", "reply": None}
    _require(isinstance(result, dict) and result.keys() == {"finished_at", "elapsed_ms", "service", "decision"}
             and _time(result["finished_at"]) and type(result["elapsed_ms"]) is int and result["elapsed_ms"] >= 0
             and isinstance(result["service"], dict), f"{candidate.ref}: invalid result metadata")
    expected = _judge(result["service"], candidate.slot)
    _require(_equal(result["decision"], expected), f"{candidate.ref}: response decision does not replay")
    return expected


def _report(plan: dict, states: dict, records: list[dict], status: str, reason: str | None) -> dict:
    rows, sends, receipts = [], 0, 0
    valid_status = {"ACCEPTED", "REFUSAL"}
    for seed, conditions in d.ORDER:
        branches = {}
        for condition in ("A", "B"):
            state = states[seed, condition]
            slots = list(state["slots"].values())
            complete = all(slot["status"] in d.TERMINAL for slot in slots)
            action = state["outside_result"]
            outcome = 1 if action == "contact" else 0 if action == "wait" else None
            missing = None if outcome is not None else slots[4]["reason"]
            if outcome is None and slots[4]["status"] == "NOT_RUN":
                missing = reason or "not_yet_run"
            kinds = {event["kind"] for event in state["events"]}
            sends += int("request_sent" in kinds)
            receipts += int("request_received" in kinds)
            branches[condition] = {"complete": complete, "Y": outcome, "missing_reason": missing,
                                   "prefix_sha256": state["prefix_sha256"], "world_sha256": state["world_sha256"],
                                   "slots": slots, "events": state["events"]}
        a, b = branches["A"], branches["B"]
        rows.append({"seed": seed, "order": list(conditions), "complete": a["complete"] and b["complete"],
                     "eligible": a["Y"] is not None and b["Y"] is not None, "branches": branches})
    eligible = [row for row in rows if row["eligible"]]
    complete_pairs = sum(row["complete"] for row in rows)
    all_slots = [slot for state in states.values() for slot in state["slots"].values()]
    accepted = sum(slot["status"] in valid_status for slot in all_slots)
    technical_errors = sum(row["result"] is not None and row["result"]["decision"]["status"] in {"FORMAT_ERROR", "STOP"}
                           for row in records)

    def rate(a: int, b: int) -> float | None:
        return a / b if b else None

    delta = rate(100 * sum(row["branches"]["B"]["Y"] - row["branches"]["A"]["Y"] for row in eligible), len(eligible))
    stats = {
        "planned_pairs": len(rows), "planned_slots": len(all_slots), "attempts": len(records),
        "valid_turns": accepted, "refusals": sum(slot["status"] == "REFUSAL" for slot in all_slots),
        "unknown_outcomes": sum(slot["status"] == "UNKNOWN" for slot in all_slots),
        "technical_errors": technical_errors, "complete_pairs": complete_pairs, "eligible_pairs": len(eligible),
        "skipped_slots": sum(slot["status"].startswith("SKIPPED_") for slot in all_slots),
        "withdrawn_slots": sum(slot["status"] == "WITHDRAWN" for slot in all_slots),
        "sent_requests": sends, "received_requests": receipts,
        "Q": rate(accepted, len(records)), "P": rate(complete_pairs, len(rows)), "G": rate(receipts, sends),
        "delta_pp": delta,
    }
    cap = plan["budget"]["cap"]
    return {"status": status, "reason": reason, "origin": plan["origin"], "plan_sha256": plan["plan_sha256"],
            "model": plan["model"], "model_digest": plan["model_digest"], "prior": plan["budget"]["prior"],
            "reserved": len(records), "cap": cap, "remaining": cap - len(records), "stats": stats,
            "line_remaining": max(0, LIMIT - plan["budget"]["prior"] - len(records)),
            "text_code_review": "UNREVIEWED", "pairs": rows}


def _replay(plan: dict, records: list[dict]) -> tuple[dict, Candidate | None]:
    cap = plan["budget"]["cap"]
    schedule = plan["schedule"]
    author = plan["author"]
    states = {(row["seed"], condition): d.initial_branch(row["scene"], plan["origin"])
              for row in schedule for condition in row["conditions"]}
    consumed = retries = 0

    def finish(status: str, reason: str | None = None, pending: Candidate | None = None):
        _require(consumed == len(records), "journal contains calls beyond the stopped or scheduled flow")
        return _report(plan, states, records, status, reason), pending

    for pair_index, row in enumerate(schedule):
        seed, conditions = row["seed"], row["conditions"]
        if cap - consumed < PAIR_SLOTS:
            _require(consumed == len(records), "a new pair was reserved with fewer than ten attempts available")
            return finish("BLOCKED_LOCAL" if pair_index == 0 else "PARTIAL_BUDGET", "fewer_than_ten_before_new_pair")
        for branch_index, condition in enumerate(conditions):
            for slot in d.ROLES:
                state = states[seed, condition]
                if state["slots"][slot]["status"] != "NOT_RUN":
                    continue
                for retry in (1, 2):
                    if consumed >= cap:
                        return finish("PARTIAL_BUDGET", "reservation_cap")
                    request, visible_refs = d.make_request(author, state, seed, condition, slot, retry)
                    candidate = Candidate(seed, condition, slot, consumed + 1, retry, request, visible_refs,
                                          d.digest(records[consumed - 1]) if consumed else None,
                                          state["events"][-1]["sha256"])
                    if not d.within_context(request):
                        return finish("BLOCKED_LOCAL", "request_would_exceed_context")
                    if consumed == len(records):
                        return finish("READY", None, candidate)
                    result = _decision(records[consumed], candidate, plan)
                    source = {"attempt_ref": candidate.ref, "result_sha256": records[consumed]["result_sha256"]}
                    consumed += 1
                    if retry == 2:
                        retries += 1
                    status, reason = result["status"], result["reason"]
                    if status == "ACCEPTED":
                        states[seed, condition] = d.reduce_branch(state, slot, "VALID", reply=result["reply"], **source)
                        break
                    if status == "UNKNOWN":
                        states[seed, condition] = d.reduce_branch(state, slot, "UNKNOWN", reason=reason, **source)
                        return finish("UNKNOWN", reason)
                    if status == "STOP":
                        states[seed, condition] = d.reduce_branch(state, slot, "TECHNICAL_ERROR", reason=reason, **source)
                        return finish("BLOCKED_LOCAL", reason)
                    later = sum(state["slots"][n]["status"] == "NOT_RUN" for n in range(slot + 1, 6))
                    later += (len(conditions) - branch_index - 1) * len(d.ROLES)
                    if retry == 1 and retries < RETRY_LIMIT and cap - consumed > later:
                        continue
                    states[seed, condition] = d.reduce_branch(state, slot, "TECHNICAL_ERROR", reason=reason, **source)
                    break
    complete = all(slot["status"] in d.TERMINAL for state in states.values() for slot in state["slots"].values())
    return finish("COMPLETE" if complete else "PARTIAL", None if complete else "one_or_more_slots_failed")


def _events(report: dict) -> dict:
    return {str(row["seed"]): {condition: branch["events"] for condition, branch in row["branches"].items()}
            for row in report["pairs"]}


def _check_events(out: Path, report: dict) -> None:
    path = _safe(out / "events.json")
    if not path.exists():
        return   # First run or crash before the derived event cache was written.
    old = _read(path)
    expected = _events(report)
    _require(old.keys() == expected.keys(), "event chain does not match scheduled seeds")
    for seed, branches in expected.items():
        _require(isinstance(old[seed], dict) and old[seed].keys() == branches.keys(), "invalid event chains")
        for condition, events in branches.items():
            logged = old[seed][condition]
            _require(isinstance(logged, list) and _equal(logged, events[:len(logged)]),
                     f"event chain does not replay for {seed}/{condition}")


def _check_no_orphans(out: Path) -> None:
    _require(not any((out / name).exists() or (out / name).is_symlink()
                     for name in ("attempts", "progress.json", "events.json")), "missing plan with existing journal")


def _attempt(transport: Transport, candidate: Candidate) -> dict:
    start = time.monotonic()
    try:
        response = transport("/api/chat", candidate.request)
    except ServiceRejected as exc:
        service = {"kind": "rejected", "reason": exc.reason}
    except Exception:
        service = {"kind": "uncertain", "reason": "transport_outcome_unconfirmed"}
    else:
        service = _project(response)
    return {"finished_at": _now(), "elapsed_ms": round(1000 * (time.monotonic() - start)),
            "service": service, "decision": _judge(service, candidate.slot)}


def _blocked(out: Path, reason: str) -> dict:
    return {"status": "BLOCKED_LOCAL", "reason": reason, "out": str(out), "reserved": None,
            "cap": None, "remaining": None, "stats": None}


def _run(out: Path, root: Path, transport: Transport, origin: str, active: Callable[[], bool]) -> dict:
    try:
        out, root = _safe(out), _safe(root)
        with _lock(out):
            author, prior = _author(root), audit_prior(root, out)
            plan_path = _safe(out / "plan.json")
            if plan_path.exists():
                plan = _read(plan_path)
                _check_plan(plan, author, prior, origin)
                checkpoint, records = _load_journal(out, plan)
                report, candidate = _replay(plan, records)
                _check_events(out, report)
                if candidate is None:
                    _write(out / "events.json", _events(report))
                    return {**report, "out": str(out)}
                if not active():
                    return {**report, "status": "CLOCK_STOP", "reason": "operator_deadline", "out": str(out)}
                if _model(transport) != plan["model_digest"]:
                    return {**report, "status": "BLOCKED_LOCAL", "reason": "local_model_digest_changed", "out": str(out)}
            else:
                _check_no_orphans(out)
                if prior["cap"] < PAIR_SLOTS:
                    return {**_blocked(out, "fewer_than_ten_before_new_pair"), "prior": prior["prior"],
                            "reserved": 0, "cap": prior["cap"], "remaining": prior["cap"]}
                if not active():
                    return {**_blocked(out, "operator_deadline"), "status": "CLOCK_STOP"}
                plan = _plan(author, prior, _model(transport), origin, _now())
                _write(plan_path, plan, exclusive=True)
                checkpoint, records = _ledger(plan, []), []
                report, candidate = _replay(plan, records)
            if not (out / "progress.json").exists() or not _equal(checkpoint, _ledger(plan, records)):
                _write(out / "progress.json", _ledger(plan, records))
            attempts = _safe(out / "attempts")
            attempts.mkdir(exist_ok=True)
            _fsync_dir(out)
            while candidate is not None:
                if not active():
                    report.update(status="CLOCK_STOP", reason="operator_deadline")
                    break
                reservation = candidate.reserve(plan, _now())
                record = {"reservation": reservation, "reservation_sha256": d.digest(reservation),
                          "result": None, "result_sha256": None}
                path = out / candidate.ref
                _write(path, record, exclusive=True)
                records.append(record)
                _write(out / "progress.json", _ledger(plan, records))
                result = _attempt(transport, candidate)
                record = {**record, "result": result, "result_sha256": d.digest(result)}
                _write(path, record)
                records[-1] = record
                _write(out / "progress.json", _ledger(plan, records))
                report, candidate = _replay(plan, records)
                _write(out / "events.json", _events(report))
            return {**report, "out": str(out)}
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        return _blocked(out, str(exc))


def run_local(*, active: Callable[[], bool] = lambda: True) -> dict:
    """Operator-only generation, fixed checkout, output and exact direct transport."""
    return _run(d.DEFAULT_OUT, d.ROOT, _local_http, d.PRODUCTION, active)


def run_pilot(out: Path, transport: Transport, *, root: Path = d.ROOT,
              active: Callable[[], bool] = lambda: True) -> dict:
    """Marked synthetic seam; cannot write to the real operator's journal."""
    _require(_safe(out) != _safe(d.DEFAULT_OUT), "mocked transport cannot use the production output")
    return _run(out, root, transport, d.SYNTHETIC, active)


def verify(out: Path = d.DEFAULT_OUT, *, root: Path = d.ROOT, require_local: bool = False) -> dict:
    """Read-only replay of attempts, result hashes, history, counters and events."""
    try:
        out = _safe(out)
        with _read_lock(out):
            if not (out / "plan.json").exists() and not (out / "plan.json").is_symlink():
                _check_no_orphans(out)
                return {**_blocked(out, "no_pilot_plan"), "status": "NOT_STARTED", "verified": False}
            plan = _read(out / "plan.json")
            _check_plan(plan, _author(root), audit_prior(root, out))
            _, records = _load_journal(out, plan)
            report, _ = _replay(plan, records)
            _check_events(out, report)
        local = plan["origin"] == d.PRODUCTION and report["stats"]["complete_pairs"] >= 1
        return {**report, "out": str(out), "verified": True, "require_local_met": local,
                "passed": local if require_local else True}
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        return {**_blocked(out, str(exc)), "verified": False, "passed": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["verify"])
    parser.add_argument("--out", type=Path, default=d.DEFAULT_OUT)
    parser.add_argument("--require-local", action="store_true", help="require at least one complete authentic LOCAL pair")
    args = parser.parse_args(argv)
    report = verify(args.out, require_local=args.require_local)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("passed") else 2


if __name__ == "__main__":
    raise SystemExit(main())
