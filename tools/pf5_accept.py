#!/usr/bin/env python3
"""Offline PF5 acceptance for G1–G5 (no Ollama; --require-local only replays saved attempts)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "pf5-s01"
ACCEPT = OUT / "accept"
STAGE_ACCEPT = ROOT / "tools" / "pf5_stage_accept.py"
DEFAULT_LOCAL_OUT = ROOT / "runs/pf5-s01/local-s01"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from psyforge.pf5 import branches, catalog, dialogue as d, evidence as e, memory, research, world


@dataclass
class Check:
    id: str
    ok: bool
    detail: str = ""


@dataclass
class GateReport:
    gate: str
    title: str
    status: str
    checks: list[Check] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    native_x11_required: list[str] = field(default_factory=list)

    def add(self, check_id: str, ok: bool, detail: str = "") -> None:
        self.checks.append(Check(check_id, ok, detail))

    def finalize(self) -> None:
        if any(not row.ok for row in self.checks):
            self.status = "FAIL"
        elif not self.checks and self.status == "PENDING":
            self.status = "SKIP"
        elif self.status == "PENDING":
            self.status = "PASS"


def _play(state: dict, *commands: str | tuple) -> dict:
    for command in commands:
        state = world.reduce(state, *command) if isinstance(command, tuple) else world.reduce(state, command)
    return state


def _by_action(state: dict, action: str) -> dict:
    return next(event for event in state["events"] if event["action"] == action)


def _at_w2(**kwargs: Any) -> dict:
    return _play(
        world.initial_state("S01", **kwargs),
        "begin",
        "note_lateness",
        "offer_figures",
        "no_figures",
        "question_a",
        "ask",
        "acknowledge_lateness",
        "keep_placement",
        "close_meeting",
        "advance_world",
    )


def check_g1_document() -> GateReport:
    """Fifteen source cards, provenance boundaries, no prompt leakage (no HTTP)."""
    report = GateReport("G1", "документальная проверка", "PENDING")
    case = catalog.load_case()
    cards = {row["id"]: row for row in case["document"]["items"]}
    report.add("card_count_15", len(cards) == 15 and list(cards) == [f"D{i:02}" for i in range(1, 16)])
    d05, d06 = cards["D05"], cards["D06"]
    report.add("d05_page_9", d05.get("page") == 9 and d05.get("kind") == "наблюдение")
    report.add("d06_interpretation", d06.get("kind") == "интерпретация")
    workshop = case["workshop"]
    report.add(
        "request_not_in_document",
        workshop["request"] not in json.dumps(case["document"], ensure_ascii=False),
    )
    provenance = {claim["provenance"] for rows in case["baseline"].values() for claim in rows}
    report.add(
        "provenance_kinds",
        provenance == {"DOCUMENTED", "INTERPRETATION", "SYNTHETIC", "OBSERVED", "UNKNOWN"},
    )
    for cid in ("D05", "D06"):
        historical = next(
            c for rows in case["baseline"].values() for c in rows if c.get("citation_ids") == [cid]
        )
        expected = "OBSERVED" if cid == "D05" else "INTERPRETATION"
        report.add(f"{cid.lower()}_labeled", historical["provenance"] == expected)

    marker = "PF5_ACCEPT_LATE_OBS_MUTATION"
    mutated = deepcopy(case)
    mutated["document"]["items"][-1]["text"] = marker
    before = json.dumps(catalog.role_prompt_projection("client", request_agreed=True), ensure_ascii=False)
    with patch.object(catalog, "load_document", return_value=mutated["document"]):
        after = json.dumps(catalog.role_prompt_projection("client", request_agreed=True), ensure_ascii=False)
    report.add("late_observation_isolated", before == after and marker not in before)
    forbidden = re.compile(r"P-01|D\d{2}|Chakhssi|10\.1037", re.I)
    for role in ("client", "guide", "representative", "staff"):
        projected = catalog.role_prompt_projection(role, request_agreed=True)
        report.add(f"role_projection_{role}", forbidden.search(json.dumps(projected, ensure_ascii=False)) is None)
    report.evidence = {
        "document_case_id": case["document"]["case_id"],
        "workshop_case_id": workshop["case_id"],
        "card_ids": list(cards),
        "d05_pdf_page": d05.get("page"),
        "d06_kind": d06.get("kind"),
    }
    report.finalize()
    return report


def check_g2_parent_scene() -> GateReport:
    """Reducer logic is not native UI; stage harness is separate (pf5_stage_accept)."""
    report = GateReport(
        "G2",
        "родительская сцена и роли",
        "PENDING",
        native_x11_required=[
            "lab_main: «Начать встречу», «Я сейчас», «Ожидание», перемещение/поворот/подтверждение/снятие роли",
            "проверка ring, подписей, журналов и отклонённого назначения в реальном окне",
            "постановка без фигур, занятая точка, остановка между ходами через рабочие элементы",
        ],
    )
    stage_roots = sorted((OUT / "stage-native").glob("*/stage-acceptance.json")) if (OUT / "stage-native").is_dir() else []
    for path in stage_roots:
        payload = json.loads(path.read_text(encoding="utf-8"))
        report.add(f"stage_native_{path.parent.name}", payload.get("result") == "PASS")
    if STAGE_ACCEPT.is_file():
        report.evidence["stage_accept_tool"] = str(STAGE_ACCEPT.relative_to(ROOT))
        report.evidence["stage_accept_note"] = (
            "pf5_stage_accept.py exercises embeddable stage on private Xvfb; it does not replace "
            "G2 clicks through PsyForgeWhite/pf5/lab_main.gd."
        )
    report.evidence["stage_native_artifacts"] = [str(p.relative_to(ROOT)) for p in stage_roots]
    if not stage_roots:
        report.add("stage_native_artifacts_present", False, "no stage-native/stage-acceptance.json yet")
    lab_main_traces = {
        "coordinator_full": OUT / "coordinator-full" / "trace.json",
        "coordinator_s02_stop": OUT / "coordinator-s02" / "trace.json",
        "coordinator_g2_reject": OUT / "coordinator-g2-reject" / "trace.json",
        "coordinator_g2_extra": OUT / "coordinator-g2-extra" / "trace.json",
    }
    pending: list[str] = []
    for key, path in lab_main_traces.items():
        if path.is_file():
            payload = json.loads(path.read_text(encoding="utf-8"))
            report.add(f"lab_main_{key}", payload.get("status") == "PASS")
            report.evidence[f"lab_main_{key}"] = str(path.relative_to(ROOT))
        else:
            pending.append(str(path.relative_to(ROOT)))
    if pending:
        report.evidence["lab_main_traces_pending"] = pending
    g2_extra = lab_main_traces["coordinator_g2_extra"]
    g2_extra_ok = False
    if g2_extra.is_file():
        extra_payload = json.loads(g2_extra.read_text(encoding="utf-8"))
        g2_extra_ok = extra_payload.get("status") == "PASS"
        proofs = extra_payload.get("proofs", {})
        fig = proofs.get("figures", {})
        empty = proofs.get("empty_staging", {})
        report.add("lab_main_ring_journal_occupied", g2_extra_ok and fig.get("ring_after_role_bind")
                   and fig.get("journal_grew") and fig.get("signatures") and fig.get("occupied_rejected"),
                   "" if g2_extra_ok else "coordinator-g2-extra trace missing or FAIL")
        report.add("lab_main_empty_staging", g2_extra_ok and empty.get("no_figures_event")
                   and empty.get("empty_staging_no_placeables"), "")
    if g2_extra_ok:
        report.evidence["g2_gap"] = (
            "lab_main X11 covers ring/journal signatures/occupied-point and empty staging via coordinator-g2-extra."
        )
    else:
        report.evidence["g2_gap"] = (
            "lab_main X11 still lacks ring/journal/rejected-assignment/no-figure/occupied-point proofs; "
            "stage-native PASS covers embeddable stage only. Missing optional traces stay pending, not FAIL."
        )
    report.finalize()
    if report.status == "PASS" and not g2_extra_ok:
        report.status = "PARTIAL"
    elif report.status != "FAIL" and g2_extra_ok and all(row.ok for row in report.checks):
        report.status = "PASS"
    return report


def check_g3_causal_world() -> GateReport:
    """S01 fork at W2: shared prefix, receipt custody, research measures, memory."""
    report = GateReport("G3", "проверяемая причина", "PENDING")
    shared = _at_w2(channel=True, seed=7)
    left = _play(branches.fork(shared, branch_id="accept:left"), "contact", "check_delivery", "advance_world")
    right = _play(branches.fork(shared, branch_id="accept:right"), "wait", "advance_world")
    prefix = branches.common_prefix(left, right)
    report.add("shared_world_hash", left["world_hash"] == right["world_hash"] == shared["world_hash"])
    report.add("shared_prefix_hash", prefix["hash"] == left["prefix_hash"] == right["prefix_hash"])
    report.add("prefix_before_w2_decision", prefix["count"] == _by_action(left, "contact")["ordinal"] - 1)
    report.add("receipt_only_on_send", left["objects"]["receipt"]["holder"] == "client")
    report.add("no_receipt_on_wait", right["objects"]["receipt"]["holder"] is None)
    report.add("time_never_confirmed", not left["facts"]["time_confirmed"] and not right["facts"]["time_confirmed"])
    send, receipt = _by_action(left, "contact"), _by_action(left, "check_delivery")
    note = branches.explain(left, receipt["id"], other=right)
    report.add("causal_chain_linked", note["status"] == "linked" and note["chain"] == [send["id"], receipt["id"]])
    comparison = branches.compare(left, right)
    report.add(
        "first_difference_is_contact",
        comparison["first_difference"]["action"]["left"] == send["id"],
    )
    chart = research.project(left["events"])
    report.add("research_project_definitions", len(chart["definitions"]) == 14)
    chapter = research.chapter_report(left, right)
    report.add("chapter_report_sections", len(chapter) >= 12)
    report.add(
        "chapter_report_receipt_limit",
        any("Квитанция не подтверждает время" in row["text"] for row in chapter),
    )
    mem = memory.build(left)
    report.add("memory_eight_categories", len(mem["categories"]) == 8)
    with __import__("tempfile").TemporaryDirectory() as folder:
        root = Path(folder)
        branches.save_session("session.json", {"active": "left", "branches": {"left": left, "right": right}}, root=root)
        reopened = branches.load_session(root / "session.json", root=root)
        report.add("save_reopen_session", reopened["branches"]["left"]["content_hash"] == left["content_hash"])
    report.evidence = {
        "world_sha256": left["world_hash"],
        "prefix_sha256": left["prefix_hash"],
        "delivery_event": receipt["id"],
        "explain_status": note["status"],
    }
    report.finalize()
    return report


def check_g4_negatives() -> GateReport:
    """Channel-off receipts, tampering, invalid moves — without pretending success."""
    report = GateReport("G4", "отрицательные сценарии", "PENDING")
    blocked_a, blocked_b = branches.demonstration_pair(channel=False)
    for label, state in (("blocked_a", blocked_a), ("blocked_b", blocked_b)):
        report.add(f"{label}_no_receipt", state["objects"]["receipt"]["holder"] is None)
        report.add(f"{label}_undelivered", state["objects"]["request"]["status"] == "undelivered")
    report.add(
        "blocked_branches_equal",
        all(v is None for v in branches.compare(blocked_a, blocked_b)["first_difference"].values()),
    )
    forged = deepcopy(blocked_a)
    receipt = _by_action(forged, "check_delivery")
    receipt["cause_refs"] = [forged["events"][-1]["id"]]
    receipt["record_hash"] = world.digest({k: v for k, v in receipt.items() if k != "record_hash"})
    forged["content_hash"] = world._state_hash(forged)
    try:
        branches.verify(forged)
        report.add("tampered_branch_rejected", False, "verify accepted forged causal link")
    except branches.BranchError:
        report.add("tampered_branch_rejected", True)
    rejected = _play(
        world.initial_state("S01"),
        "begin",
        "note_lateness",
        "offer_figures",
        "agree_figures",
        "nominate",
        "decline_role",
        "decline_role",
    )
    report.add("declined_roles_absent", not rejected["roles"])
    report.add(
        "declined_role_no_observation_events",
        not any(row["type"] in {"assign", "observation"} for row in rejected["events"]),
    )
    closed = _play(rejected, "question_b", "hold", "keep_placement", "close_meeting")
    report.add("declined_role_meeting_can_close", closed["meeting_status"] == "closed")
    with patch.object(e, "_local_http", side_effect=AssertionError("network during verify")):
        local = e.verify(DEFAULT_LOCAL_OUT, root=ROOT) if DEFAULT_LOCAL_OUT.is_dir() else {"verified": False}
    report.add("local_replay_no_network", bool(local.get("verified")))
    report.evidence = {"local_verify_status": local.get("status"), "verified": local.get("verified")}
    report.finalize()
    return report


def _attempt_digest_audit(out: Path) -> list[dict]:
    rows = []
    for path in sorted((out / "attempts").glob("*.json")):
        record = e._read(path)
        reservation, result = record["reservation"], record.get("result")
        rows.append(
            {
                "file": path.name,
                "call_id": reservation.get("call_id"),
                "reservation_digest_ok": record["reservation_sha256"] == d.digest(reservation),
                "request_sha256": reservation.get("request_sha256"),
                "result_digest_ok": result is None or record["result_sha256"] == d.digest(result),
                "attempt_ref": f"attempts/{path.name}",
            }
        )
    return rows


def check_g5_model_audit(*, require_local: bool) -> GateReport:
    """Saved LOCAL-PF5 attempts: replay, request hashes, prior budget, no P-01 leakage."""
    report = GateReport("G5", "модель и аудит", "PENDING")
    prior = e.audit_prior(ROOT, DEFAULT_LOCAL_OUT)
    report.add("prior_budget_accounted", prior["prior"] >= 71 and prior["cap"] <= 24)
    if not (DEFAULT_LOCAL_OUT / "plan.json").is_file():
        report.add("pilot_journal_present", False, str(DEFAULT_LOCAL_OUT.relative_to(ROOT)))
        report.finalize()
        return report
    with patch.object(e, "_local_http", side_effect=AssertionError("network during verify")):
        replay = e.verify(DEFAULT_LOCAL_OUT, root=ROOT, require_local=require_local)
    report.add("journal_replay_verified", replay.get("verified") is True)
    report.add("production_origin", replay.get("origin") == d.PRODUCTION)
    if require_local:
        report.add("require_local_met", replay.get("require_local_met") is True)
    digests = _attempt_digest_audit(DEFAULT_LOCAL_OUT)
    report.add("attempt_digests", all(row["reservation_digest_ok"] and row["result_digest_ok"] for row in digests))
    forbidden = re.compile(r"\bP-01\b|Chakhssi|10\.1037", re.I)
    for path in sorted((DEFAULT_LOCAL_OUT / "attempts").glob("*.json")):
        text = path.read_text(encoding="utf-8")
        report.add(f"no_p01_in_{path.name}", forbidden.search(text) is None)
    events_path = DEFAULT_LOCAL_OUT / "events.json"
    if events_path.is_file():
        events = json.loads(events_path.read_text(encoding="utf-8"))
        report.evidence["event_seeds"] = sorted(events)
    report.evidence = {
        **report.evidence,
        "prior": prior,
        "stats": replay.get("stats"),
        "text_code_review": replay.get("text_code_review"),
        "attempt_digests": digests,
        "passed": replay.get("passed"),
        "eligible_pairs": (replay.get("stats") or {}).get("eligible_pairs"),
        "delta_pp": (replay.get("stats") or {}).get("delta_pp"),
    }
    report.finalize()
    return report


def run_acceptance(*, require_local: bool) -> dict[str, Any]:
    gates = [
        check_g1_document(),
        check_g2_parent_scene(),
        check_g3_causal_world(),
        check_g4_negatives(),
        check_g5_model_audit(require_local=require_local),
    ]
    mandatory = [g for g in gates if g.gate != "G2"]
    offline_ok = all(g.status == "PASS" for g in mandatory)
    if require_local:
        offline_ok = offline_ok and gates[-1].checks and all(
            c.ok for c in gates[-1].checks if c.id == "require_local_met"
        )
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "offline",
        "require_local": require_local,
        "passed": offline_ok,
        "related_tools": {
            "pf5_stage_accept": str(STAGE_ACCEPT.relative_to(ROOT)),
            "evidence_verify": "psyforge.pf5.evidence.verify",
        },
        "gates": {g.gate: {"title": g.title, "status": g.status} for g in gates},
        "native_x11_remaining": [] if gates[1].status == "PASS" else gates[1].native_x11_required,
    }
    return {"summary": summary, "gates": [asdict(g) for g in gates]}


def write_reports(payload: dict[str, Any], accept_dir: Path = ACCEPT) -> Path:
    accept_dir = accept_dir.resolve()
    if not accept_dir.is_relative_to(OUT.resolve()):
        raise ValueError(f"accept output must stay under {OUT}")
    accept_dir.mkdir(parents=True, exist_ok=True)
    for gate in payload["gates"]:
        path = accept_dir / f"{gate['gate'].lower()}.json"
        path.write_text(json.dumps(gate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    main = accept_dir / "acceptance.json"
    main.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="run offline G1–G5 verification")
    parser.add_argument(
        "--require-local",
        action="store_true",
        help="also require a verified production LOCAL-PF5 journal (no generation)",
    )
    parser.add_argument("--out", type=Path, default=ACCEPT, help="directory for JSON evidence (default: runs/pf5-s01/accept)")
    args = parser.parse_args(argv)
    if not args.offline:
        parser.error("only --offline is supported")
    payload = run_acceptance(require_local=args.require_local)
    dest = write_reports(payload, args.out)
    summary = payload["summary"]
    for gate, meta in summary["gates"].items():
        print(f"{meta['status']:7} {gate} {meta['title']}")
    print("PASS" if summary["passed"] else "FAIL", "PF5_OFFLINE", dest.relative_to(ROOT))
    return 0 if summary["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())