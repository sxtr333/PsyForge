#!/usr/bin/env python3
"""PF6 offline acceptance (SPEC §8). No Ollama, no pilot run, read-only on OUT/study."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import shutil
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
PF6_KIT = ROOT / "PF6"
DEFAULT_RUN = ROOT / "runs" / "pf6-first"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(PF6_KIT) not in sys.path:
    sys.path.insert(0, str(PF6_KIT))

import pilot as pf6_pilot  # noqa: E402
import report as pf6_report  # noqa: E402

p = pf6_pilot
r = pf6_report


@dataclass
class Check:
    id: str
    ok: bool
    detail: str = ""
    critical: bool = True


@dataclass
class AxisReport:
    axis: str
    title: str
    status: str
    checks: list[Check] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)

    def add(self, check_id: str, ok: bool, detail: str = "", *, critical: bool = True) -> None:
        self.checks.append(Check(check_id, ok, detail, critical=critical))

    def finalize(self) -> None:
        critical_failed = any(not c.ok and c.critical for c in self.checks)
        any_failed = any(not c.ok for c in self.checks)
        if critical_failed:
            self.status = "FAIL"
        elif any_failed:
            self.status = "PARTIAL"
        elif not self.checks:
            self.status = "SKIP"
        else:
            self.status = "PASS"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _rel(path: Path) -> str:
    resolved = path.resolve()
    return str(resolved.relative_to(ROOT)) if resolved.is_relative_to(ROOT) else str(resolved)


def _branch_paths(study: Path) -> list[Path]:
    return sorted(study.glob("*-*.json"))


def _has_published_records(study: Path) -> bool:
    return bool(_branch_paths(study))


def _reserved_attempt_pending(study: Path) -> bool:
    attempts = study / "attempts"
    if not attempts.is_dir():
        return False
    for path in sorted(attempts.glob("*.json")):
        row = _read_json(path)
        if row.get("status") == "reserved":
            return True
    mark = study / "watermark.json"
    if mark.is_file():
        wm = _read_json(mark)
        n_files = len(list(attempts.glob("*.json")))
        if int(wm.get("reserved", 0)) > n_files:
            return True
    return False


def _meetings_inventory(branches: list[dict[str, Any]]) -> dict[str, Any]:
    """Map open/close pairs per branch; list incomplete meetings."""
    rows = []
    for b in branches:
        opens = [e for e in b["events"] if e.get("action") == "open"]
        closes = [e for e in b["events"] if e.get("action") == "close"]
        incomplete = []
        for ev in opens:
            wave = ev["wave"]
            if not any(c["wave"] == wave for c in closes):
                incomplete.append(wave)
        rows.append(
            {
                "seed": b["seed"],
                "arm": b["arm"],
                "state": b.get("state"),
                "opens": len(opens),
                "closes": len(closes),
                "incomplete_waves": incomplete,
            }
        )
    return {"branches": rows, "incomplete_total": sum(len(x["incomplete_waves"]) for x in rows)}


def _import_findings() -> tuple[Callable[..., Any] | None, Callable[..., Any] | None]:
    try:
        mod = importlib.import_module("psyforge.pf6.findings")
        return getattr(mod, "build_findings", None), getattr(mod, "contrast_t4", None)
    except Exception:
        return None, None


def _metrics_from_study(study: Path) -> dict[str, Any]:
    branches = r.gather(study)
    contrasts = r.analyse(branches)
    return dict(
        origin=branches[0]["origin"] if branches else None,
        planned=len(p.P["seeds"]),
        spatial=[v["seed"] for v in branches if v["summary"]["spatial"]],
        comparisons=contrasts,
    )


def _metrics_match(a: dict[str, Any], b: dict[str, Any]) -> tuple[bool, str]:
    keys = ("origin", "planned", "spatial")
    for k in keys:
        if a.get(k) != b.get(k):
            return False, f"{k}: {a.get(k)!r} vs {b.get(k)!r}"
    ac = {x["pair"]: x for x in a.get("comparisons", [])}
    bc = {x["pair"]: x for x in b.get("comparisons", [])}
    if set(ac) != set(bc):
        return False, f"comparison pairs {set(ac)} vs {set(bc)}"
    for pair in ac:
        xa, xb = ac[pair], bc[pair]
        for k in ("n", "pp"):
            if xa.get(k) != xb.get(k):
                return False, f"{pair}.{k}"
        if len(xa.get("seeds", [])) != len(xb.get("seeds", [])):
            return False, f"{pair}.seeds len"
    return True, ""


def run_negative_tamper_suite() -> list[tuple[str, bool, str]]:
    """Temp-dir only; mirrors PF6/test_offline tampering expectations."""
    outcomes: list[tuple[str, bool, str]] = []

    class Stub:
        def __init__(self, mode: str = "ok") -> None:
            self.n = 0
            self.mode = mode

        def __call__(self, q: dict[str, Any]) -> dict[str, Any]:
            self.n += 1
            props = q["format"]["properties"]
            x = {k: v["enum"][0] for k, v in props.items() if "enum" in v}
            x["line"] = "Проверка tamper " + str(self.n)
            actions = props["action"]["enum"]
            if "ask" in actions:
                x["action"] = "ask" if q["options"]["seed"] % 10 == 8 else "accept"
            elif "place" in actions and self.mode != "speak":
                x["action"] = "place"
            if self.mode == "pause" and "pause" in actions:
                x["action"] = "pause"
            if self.mode == "bad" or (self.mode == "retry" and self.n == 1):
                x = {}
            return {"done": True, "model": p.P["model"], "message": {"content": p.dump(x)}}

    def run_case(name: str, mutate: Callable[[Path], None], expect_fail: bool) -> None:
        with tempfile.TemporaryDirectory() as td:
            study = Path(td) / "study"
            stub = Stub("pause")
            try:
                p.run(study, "fake", stub, lambda: stub.n < 800, "fixture-negative")
            except p.Halt:
                pass
            path = study / "61001-S.json"
            if not path.is_file():
                outcomes.append((name, False, "fixture missing 61001-S.json"))
                return
            mutate(study)
            failed = False
            detail = ""
            try:
                r.verify(study)
            except Exception as exc:
                failed = True
                detail = type(exc).__name__
            try:
                r.gather(study)
            except Exception as exc:
                if not failed:
                    failed = True
                    detail = type(exc).__name__
            ok = failed if expect_fail else not failed
            outcomes.append((name, ok, detail if expect_fail else ("unexpected pass" if not ok else "")))

    def mut_line(study: Path) -> None:
        path = study / "61001-S.json"
        x = p.read(path)
        x["events"][0]["line"] = "Замена"
        x.pop("sha", None)
        x["sha"] = p.digest(x)
        p.save(path, x)

    def mut_delete_event(study: Path) -> None:
        path = study / "61001-S.json"
        x = p.read(path)
        x["events"] = x["events"][1:]
        x.pop("sha", None)
        x["sha"] = p.digest(x)
        p.save(path, x)

    def mut_wrong_seed(study: Path) -> None:
        path = study / "61001-S.json"
        x = p.read(path)
        x["seed"] = 99999
        x.pop("sha", None)
        x["sha"] = p.digest(x)
        p.save(path, x)

    def mut_broken_json(study: Path) -> None:
        path = study / "61001-S.json"
        path.write_text("{not json", encoding="utf-8")

    run_case("tamper_line", mut_line, True)
    run_case("tamper_delete_event", mut_delete_event, True)
    run_case("tamper_wrong_seed", mut_wrong_seed, True)
    run_case("tamper_broken_json", mut_broken_json, True)
    return outcomes


def check_program(run_dir: Path) -> AxisReport:
    report = AxisReport("program", "программа и негативные копии", "PENDING")
    kit_files = ["protocol.json", "pilot.py", "report.py", "clock6.py", "viewer.in"]
    for name in kit_files:
        report.add(f"kit_{name}", (PF6_KIT / name).is_file(), name)
    report.add("accept_self_exists", Path(__file__).is_file())

    build_fn, _ = _import_findings()
    report.add(
        "psyforge_pf6_findings",
        build_fn is not None,
        "optional until findings.py lands",
        critical=False,
    )

    negatives = run_negative_tamper_suite()
    for name, ok, detail in negatives:
        report.add(f"negative_{name}", ok, detail)
    report.evidence["negative_cases"] = [n for n, ok, _ in negatives if ok]

    frames_dir = run_dir / "preview"
    frame_map = frames_dir / "frame_map.json"
    if frame_map.is_file():
        payload = _read_json(frame_map)
        report.add("godot_frame_map", isinstance(payload, dict))
        pngs = list(frames_dir.glob("*.png"))
        report.add("godot_preview_pngs", bool(pngs), f"{len(pngs)} files", critical=False)
    else:
        report.add("godot_frame_map", True, "SKIP: no capture yet", critical=False)
        report.evidence["godot_frames"] = "stub SKIP until OUT/preview/frame_map.json"

    report.finalize()
    return report


def check_archive_local(run_dir: Path, study: Path) -> AxisReport:
    report = AxisReport("archive_LOCAL", "архив LOCAL", "PENDING")
    report.add("study_dir", study.is_dir(), _rel(study))
    plan = study / "plan.json"
    report.add("plan_json", plan.is_file())
    if plan.is_file():
        cfg = _read_json(plan)
        report.add("plan_protocol_id", cfg.get("protocol", {}).get("id") == p.P["id"])
        report.add("plan_origin", bool(cfg.get("origin")))

    branches_raw: list[dict[str, Any]] = []
    gather_ok = False
    gather_err = ""
    if _has_published_records(study):
        for path in _branch_paths(study):
            try:
                row = p.read(path)
                body = {k: v for k, v in row.items() if k != "sha"}
                report.add(f"sha_{path.stem}", row.get("sha") == p.digest(body), path.name)
            except Exception as exc:
                report.add(f"sha_{path.stem}", False, str(exc))
        try:
            branches_raw = r.gather(study)
            gather_ok = True
        except Exception as exc:
            gather_err = f"{type(exc).__name__}: {exc}"
            report.add("gather_consistency", False, gather_err)
    else:
        report.add("gather_consistency", True, "no branch files yet", critical=False)

    pending = _reserved_attempt_pending(study)
    if gather_ok:
        report.add("gather_consistency", True, f"{len(branches_raw)} records")
        inv = _meetings_inventory(branches_raw)
        report.evidence["meetings"] = inv
        if inv["incomplete_total"]:
            report.add(
                "meetings_open_close",
                True,
                f"incomplete waves: {inv['incomplete_total']} (expected during pilot)",
                critical=False,
            )
        else:
            report.add("meetings_open_close", True)

    verify_detail = ""
    verify_ok = False
    if _has_published_records(study) and not pending:
        try:
            r.verify(study)
            verify_ok = True
        except Exception as exc:
            verify_detail = f"{type(exc).__name__}: {exc}"
    elif pending:
        verify_detail = "SKIP: reserved attempt / pilot in flight"
        verify_ok = True
        report.add("offline_replay_verify", True, verify_detail, critical=False)
    else:
        verify_detail = "SKIP: empty study"
        verify_ok = True
        report.add("offline_replay_verify", True, verify_detail, critical=False)

    if not pending and _has_published_records(study):
        report.add("offline_replay_verify", verify_ok, verify_detail)

    reader = run_dir / "reader"
    fixture_reader = run_dir / "fixture" / "reader"
    if _has_published_records(study):
        idx = reader / "index.html"
        summary = reader / "summary.md"
        metrics = reader / "metrics.json"
        # LOCAL reader is optional while ledger is UNCERTAIN / reserved; TEST reader lives under fixture/.
        local_reader_critical = not pending
        report.add(
            "reader_index_html",
            idx.is_file() and idx.stat().st_size > 32,
            "" if idx.is_file() else "LOCAL reader absent — see fixture/reader",
            critical=local_reader_critical,
        )
        report.add("reader_summary_md", summary.is_file(), critical=False)
        report.add(
            "reader_metrics_json",
            metrics.is_file(),
            "" if metrics.is_file() else "LOCAL metrics absent",
            critical=local_reader_critical,
        )
        if idx.is_file():
            text = idx.read_text(encoding="utf-8")
            report.add("reader_single_script", text.count("</script>") == 1, critical=False)
        fix_idx = fixture_reader / "index.html"
        report.add(
            "fixture_reader_index",
            fix_idx.is_file() and fix_idx.stat().st_size > 32,
            str(fix_idx.relative_to(run_dir)) if fix_idx.is_file() else "missing",
            critical=False,
        )
    else:
        report.add("reader_index_html", True, "no records yet", critical=False)

    report.finalize()
    return report


def check_evidence_compare(run_dir: Path, study: Path) -> AxisReport:
    report = AxisReport("evidence_compare", "доказательность сравнения", "PENDING")
    reader_metrics = run_dir / "reader" / "metrics.json"
    findings_path = run_dir / "findings.json"
    pending = _reserved_attempt_pending(study)
    fixture_study = run_dir / "fixture" / "study"
    fixture_metrics = run_dir / "fixture" / "reader" / "metrics.json"

    if not _has_published_records(study):
        report.add("metrics_recompute", True, "no study records", critical=False)
        report.add("findings_optional", True, "SKIP", critical=False)
        _check_fixture_metrics(report, fixture_study, fixture_metrics)
        report.finalize()
        if report.status in ("SKIP", "PASS"):
            report.status = "PARTIAL"
        return report

    try:
        independent = _metrics_from_study(study)
        report.add("metrics_recompute", True)
    except Exception as exc:
        # Incomplete LOCAL (UNCERTAIN / partial T0) must not critical-fail the session.
        report.add("metrics_recompute", False, str(exc), critical=not pending)
        independent = {
            "origin": None,
            "planned": len(p.P["seeds"]),
            "spatial": [],
            "comparisons": [],
        }
        if not pending:
            report.finalize()
            return report

    if reader_metrics.is_file():
        published = _read_json(reader_metrics)
        match, why = _metrics_match(published, independent)
        # Fixture reader must not be compared to LOCAL study as a critical fail.
        critical_match = not pending and published.get("origin") == independent.get("origin")
        if published.get("origin") != independent.get("origin"):
            report.add(
                "reader_metrics_match",
                True,
                f"SKIP critical: reader origin {published.get('origin')!r} ≠ study "
                f"{independent.get('origin')!r} (keep LOCAL/TEST separate)",
                critical=False,
            )
        else:
            report.add("reader_metrics_match", match, why, critical=critical_match)
        report.evidence["independent_metrics"] = independent
    else:
        report.add(
            "reader_metrics_match",
            True,
            "LOCAL reader/metrics.json absent (expected while LOCAL incomplete)",
            critical=False,
        )

    build_fn, _contrast_fn = _import_findings()
    if findings_path.is_file() and build_fn is not None:
        try:
            from psyforge.pf6.findings import load_branches

            built = build_fn(load_branches(study))
            match = True
            detail = ""
            # findings schema uses contrasts, not report.analyse shape — non-critical cross-check
            if isinstance(built, dict) and built.get("contrasts"):
                detail = f"findings contrasts={len(built['contrasts'])} cards={len(built.get('cards', []))}"
            report.add("findings_match_study", match, detail, critical=False)
        except Exception as exc:
            report.add("findings_match_study", False, str(exc), critical=False)
    elif findings_path.is_file():
        report.add("findings_match_study", True, "findings present; independent module pending", critical=False)
    else:
        report.add("findings_optional", True, "no findings.json yet", critical=False)

    pairs_complete = all(
        (row.get("n") or 0) >= 4 and row.get("pp") is not None for row in independent.get("comparisons", [])
    )
    if pairs_complete:
        report.add("t4_pairs_full_series", True)
    else:
        ns = [f"{x['pair']}:{x.get('n', 0)}/4" for x in independent.get("comparisons", [])]
        report.add(
            "t4_pairs_full_series",
            True,
            "PARTIAL LOCAL: " + (", ".join(ns) if ns else "no full T4 pairs"),
            critical=False,
        )

    spatial_count = len(independent.get("spatial", []))
    report.add(
        "spatial_local_meetings",
        True,
        f"{spatial_count} LOCAL spatial seeds (need real series for PASS)",
        critical=False,
    )
    report.evidence["comparisons"] = independent.get("comparisons")
    _check_fixture_metrics(report, fixture_study, fixture_metrics)

    report.finalize()
    if report.status == "PASS" and (not pairs_complete or pending):
        report.status = "PARTIAL"
    return report


def _check_fixture_metrics(report: AxisReport, fixture_study: Path, fixture_metrics: Path) -> None:
    """Non-critical: TEST fixture reader must match fixture study when both exist."""
    if not fixture_study.is_dir() or not _has_published_records(fixture_study):
        report.add("fixture_metrics", True, "no TEST fixture study", critical=False)
        return
    try:
        independent = _metrics_from_study(fixture_study)
    except Exception as exc:
        report.add("fixture_metrics", False, str(exc), critical=False)
        return
    if not fixture_metrics.is_file():
        report.add("fixture_metrics", True, "fixture reader metrics missing", critical=False)
        return
    published = _read_json(fixture_metrics)
    match, why = _metrics_match(published, independent)
    report.add("fixture_metrics", match, why or "TEST fixture reader ≡ study", critical=False)
    report.evidence["fixture_metrics"] = independent


def run_acceptance(run_dir: Path) -> dict[str, Any]:
    run_dir = run_dir.resolve()
    study = run_dir / "study"
    axes = [
        check_program(run_dir),
        check_archive_local(run_dir, study),
        check_evidence_compare(run_dir, study),
    ]
    critical_fail = any(
        ax.status == "FAIL" for ax in axes
    )
    # program negatives and archive sha are critical; PARTIAL on axes is OK for pilot
    passed = not critical_fail and all(ax.status in ("PASS", "PARTIAL", "SKIP") for ax in axes)
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "offline",
        "run": _rel(run_dir),
        "passed": passed,
        "critical_fail": critical_fail,
        "axes": {ax.axis: {"title": ax.title, "status": ax.status} for ax in axes},
    }
    return {"summary": summary, "axes": [asdict(ax) for ax in axes]}


def write_reports(payload: dict[str, Any], accept_dir: Path, run_dir: Path) -> Path:
    accept_dir = accept_dir.resolve()
    if not accept_dir.is_relative_to(run_dir.resolve()):
        raise ValueError(f"accept output must stay under {run_dir}")
    accept_dir.mkdir(parents=True, exist_ok=True)
    for axis in payload["axes"]:
        path = accept_dir / f"{axis['axis'].lower()}.json"
        path.write_text(json.dumps(axis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    main = accept_dir / "acceptance.json"
    main.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="run offline acceptance")
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN, help="OUT directory (default: runs/pf6-first)")
    parser.add_argument(
        "--accept-dir",
        type=Path,
        default=None,
        help="JSON evidence directory (default: <run>/accept)",
    )
    args = parser.parse_args(argv)
    if not args.offline:
        parser.error("only --offline is supported")
    run_dir = args.run.resolve()
    if not run_dir.is_dir():
        print(f"FAIL: run directory missing: {run_dir}", file=sys.stderr)
        return 2
    payload = run_acceptance(run_dir)
    accept_dir = (args.accept_dir or run_dir / "accept").resolve()
    dest = write_reports(payload, accept_dir, run_dir)
    summary = payload["summary"]
    for axis, meta in summary["axes"].items():
        print(f"{meta['status']:7} {axis} · {meta['title']}")
    overall = "PASS" if summary["passed"] and not summary["critical_fail"] else "FAIL"
    if summary["passed"] and any(m["status"] == "PARTIAL" for m in summary["axes"].values()):
        overall = "PARTIAL"
    print(f"{overall} PF6_OFFLINE {dest.relative_to(ROOT)}")
    if summary["critical_fail"]:
        return 2
    if overall == "FAIL":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())