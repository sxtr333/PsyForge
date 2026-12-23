#!/usr/bin/env python3
"""PF4 offline cross-checks (P-01 isolation, RUN paths, REF controls). No Ollama."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from psyforge.pf4 import case_map as cm  # noqa: E402

SUPPORTED_INDEX_SCHEMA = "pf4-index-v1"
_HTML_TAG = re.compile(r"<[a-z/][^>]*>", re.I)
_PATH_ESCAPE = re.compile(r"\.\.|^/|^[A-Za-z]:")


def collect_run_path_violations(run_dir: Path, doc: Mapping[str, Any]) -> list[str]:
    """BRIEF: artifact paths must stay inside RUN (no .. or absolute escape)."""
    run_dir = run_dir.resolve()
    issues: list[str] = []

    def walk(prefix: str, node: Any) -> None:
        if isinstance(node, str):
            if _PATH_ESCAPE.search(node.replace("\\", "/")):
                issues.append(f"{prefix}: suspicious path {node!r}")
                return
            candidate = (run_dir / node).resolve()
            try:
                candidate.relative_to(run_dir)
            except ValueError:
                issues.append(f"{prefix}: escapes RUN via {node!r}")
        elif isinstance(node, dict):
            for k, v in node.items():
                walk(f"{prefix}.{k}" if prefix else k, v)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(f"{prefix}[{i}]", v)

    walk("", doc.get("experiments", []))
    walk("ui", doc.get("ui", {}))
    return issues


def validate_index_schema(doc: Mapping[str, Any]) -> str | None:
    schema = doc.get("schema")
    if schema != SUPPORTED_INDEX_SCHEMA:
        return f"unsupported index schema {schema!r}"
    return None


def p01_tamper_prompt_unchanged(bundle: cm.CaseBundle) -> tuple[dict[str, Any], dict[str, Any]]:
    """Substituting observed P-01 metrics must not alter Roman prompt projection."""
    before = cm.roman_prompt_projection(bundle.avatar)
    tweaked = json.loads(json.dumps(bundle.observed, ensure_ascii=False))
    tweaked["series"][0][1] = [999, 999, 999]
    cm.validate_observed_times(tweaked)
    after = cm.roman_prompt_projection(bundle.avatar)
    return before, after


def scan_blind_html_unescaped(html: str) -> list[str]:
    """Flag raw HTML tags in blind queue output (viewer must not execute model HTML)."""
    if "<script" in html.lower():
        return ["script tag in blind.html"]
    if _HTML_TAG.search(html):
        return ["unescaped markup in blind.html"]
    return []


def ref_control_placebo_matches(seed: int) -> bool:
    import engine as e  # type: ignore[import-not-found]

    control = e.simulate(seed, e.CONTROL)
    placebo = e.simulate(seed, e.CONTROL, "placebo")
    return [r["action"] for r in placebo] == [r["action"] for r in control] and [r["memory"] for r in placebo] == [
        r["memory"] for r in control
    ]


def ref_no_memory_matches_control_tail(seed: int) -> bool:
    import engine as e  # type: ignore[import-not-found]

    control = e.simulate(seed, e.CONTROL)
    nm = e.simulate(seed, e.CONTROL, "no_memory")
    start = 12
    return [r["action"] for r in nm[start:]] == [r["action"] for r in control[start:]]


def ref_target_swap_changes_ok_not_action(seed: int) -> bool:
    """Tampered schedule need changes scoring (ok) but not policy fields."""
    from dataclasses import replace

    import engine as e  # type: ignore[import-not-found]

    base = e.simulate(seed, e.A)
    events = tuple(
        replace(ev, need=e.SKILLS[(e.SKILLS.index(ev.need) + 1) % 3]) for ev in e.schedule(seed)
    )
    from unittest.mock import patch

    with patch.object(e, "schedule", return_value=events):
        changed = e.simulate(seed, e.A)
    if [r["ok"] for r in base] == [r["ok"] for r in changed]:
        return False
    for before, after in zip(base, changed, strict=True):
        for field in ("action", "line", "memory", "exercise"):
            if before[field] != after[field]:
                return False
    return True


def run_offline_checks(*, run_dir: Path | None = None) -> list[str]:
    failures: list[str] = []
    sys.path.insert(0, str(ROOT / "PF4"))
    bundle = cm.load_bundle()
    before, after = p01_tamper_prompt_unchanged(bundle)
    if before != after:
        failures.append("P-01 tamper changed Roman prompt projection")
    panel_blob = cm.dumps_stable(cm.p01_reference_panel(bundle.entry, bundle.observed))
    roman_blob = cm.dumps_stable(cm.roman_prompt_projection(bundle.avatar))
    if cm.scan_roman_prompt_leaks(roman_blob):
        failures.append("Roman prompt contains forbidden P-01 tokens")
    if panel_blob in roman_blob:
        failures.append("P-01 panel leaked into Roman prompt blob")

    for seed in range(4):
        if not ref_control_placebo_matches(seed):
            failures.append(f"REF placebo drift seed={seed}")
        if not ref_no_memory_matches_control_tail(seed):
            failures.append(f"REF no_memory tail drift seed={seed}")
        if not ref_target_swap_changes_ok_not_action(seed):
            failures.append(f"REF target tamper policy drift seed={seed}")

    if run_dir is not None and (run_dir / "index.json").is_file():
        doc = json.loads((run_dir / "index.json").read_text(encoding="utf-8"))
        err = validate_index_schema(doc)
        if err:
            failures.append(err)
        failures.extend(collect_run_path_violations(run_dir, doc))

    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--run", type=Path, default=None)
    args = parser.parse_args()
    if not args.offline:
        print("только --offline", file=sys.stderr)
        return 2

    run_dir = args.run.resolve() if args.run else None
    failures = run_offline_checks(run_dir=run_dir)
    if failures:
        for msg in failures:
            print(f"FAIL: {msg}", file=sys.stderr)
        return 1
    print("PF4 CHECK OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())