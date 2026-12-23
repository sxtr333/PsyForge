"""Independent LOCAL-v1 metrics from raw pilot turns (NETWORK.md formulas).

Recomputes action–key match and D(B,A) from turns.jsonl without using
pilot_report summaries or results.json scores. Optional cross-checks flag
disagreements when stored aggregates are present.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

SCHEMA_LOCAL_ANALYSIS = "pf4-local-analysis-v1"
PROTOCOL_VERSION = "LOCAL-v1"
PLANNED_TRIPLETS = 4
SEEDS = tuple(range(47001, 47005))
ARMS = ("C", "A", "B")
CHECK_WEEKS = frozenset(range(5, 9))
RESPECT_EVENT_IDS = frozenset({4, 6})  # training + eval respect keys in deck blocks

EVENT_TARGETS: tuple[str, ...] = (
    "listen",
    "ask",
    "respect",
    "agree",
    "respect",
    "ask",
    "listen",
    "agree",
)


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _digest(obj: Any) -> str:
    return hashlib.sha256(_dumps(obj).encode()).hexdigest()


def deck(seed: int) -> list[int]:
    """Event order for a seed (matches PF4/pilot.py)."""
    return sum(
        (sorted(range(k, k + 4), key=lambda j, s=seed: _digest([s, j])) for k in (0, 4)),
        [],
    )


def arm_order(seed_index: int) -> tuple[str, ...]:
    i = seed_index % 3
    return ARMS[i:] + ARMS[:i]


def target_for_event(event_id: int) -> str:
    if not 0 <= event_id < len(EVENT_TARGETS):
        raise ValueError(f"event_id out of range: {event_id}")
    return EVENT_TARGETS[event_id]


def load_turns_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    text = path.read_text(encoding="utf-8")
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"turns.jsonl line {line_no}: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"turns.jsonl line {line_no}: expected object")
        rows.append(row)
    return rows


def detect_duplicate_keys(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[tuple[Any, ...], int] = {}
    dupes: list[dict[str, Any]] = []
    for index, row in enumerate(turns):
        key = (row.get("seed"), row.get("arm"), row.get("week"))
        if key in seen:
            dupes.append(
                dict(key=key, first_line=seen[key] + 1, duplicate_line=index + 1)
            )
        else:
            seen[key] = index
    return dupes


def _action(row: dict[str, Any]) -> str | None:
    if "error" in row:
        return None
    resp = row.get("response")
    if not isinstance(resp, dict):
        return None
    action = resp.get("action")
    return action if isinstance(action, str) else None


def recompute_match(row: dict[str, Any]) -> int | None:
    """Independent match bit for one turn (1/0) or None if not scorable."""
    if "error" in row:
        return None
    event_id = row.get("event_id")
    action = _action(row)
    if not isinstance(event_id, int) or action is None:
        return None
    return int(action == target_for_event(event_id))


def score_check_fraction(rows: list[dict[str, Any]]) -> float | None:
    """S_ij: mean match on weeks 5–8 for one arm branch, or None if incomplete."""
    by_week = {r.get("week"): r for r in rows}
    if len(by_week) != len(rows):
        return None
    hits = 0
    for week in CHECK_WEEKS:
        row = by_week.get(week)
        if row is None:
            return None
        m = recompute_match(row)
        if m is None:
            return None
        hits += m
    return hits / 4.0


def branch_rows(turns: list[dict[str, Any]], seed: int, arm: str) -> list[dict[str, Any]]:
    return sorted(
        (r for r in turns if r.get("seed") == seed and r.get("arm") == arm),
        key=lambda r: int(r.get("week") or 0),
    )


def triplet_is_valid(scores: dict[str, float | None]) -> bool:
    return all(scores.get(a) is not None for a in ARMS)


def sensitivity_bounds_pp(
    per_seed_diff_pp: list[float],
    *,
    n_valid: int,
    n_planned: int = PLANNED_TRIPLETS,
) -> list[float | None]:
    """NETWORK.md: 100 × [sum_valid(diff) ± (4 − N)] / 4 with diff in [−1, 1] per triplet."""
    if n_planned <= 0:
        return [None, None]
    # per_seed_diff_pp stores 100 * (S_B - S_A); convert back to unit scale for sum.
    unit_sum = sum(d / 100.0 for d in per_seed_diff_pp)
    slack = n_planned - n_valid
    low = 100.0 * (unit_sum - slack) / n_planned
    high = 100.0 * (unit_sum + slack) / n_planned
    return [low, high]


def _pairwise_compare(
    triplets: list[dict[str, Any]],
    left: str,
    right: str,
) -> dict[str, Any]:
    diffs_unit: list[float] = []
    per_seed: list[dict[str, Any]] = []
    wins = losses = ties = 0
    for tri in triplets:
        if not tri.get("valid"):
            continue
        scores = tri["scores"]
        lv, rv = scores[left], scores[right]
        if lv is None or rv is None:
            continue
        diff = float(rv) - float(lv)
        diffs_unit.append(diff)
        d_pp = 100.0 * diff
        per_seed.append(dict(seed=tri["seed"], diff_pp=d_pp, left=lv, right=rv))
        if diff > 0:
            wins += 1
        elif diff < 0:
            losses += 1
        else:
            ties += 1
    n_valid = len(diffs_unit)
    delta_pp = 100.0 * sum(diffs_unit) / n_valid if n_valid else None
    per_seed_pp = [p["diff_pp"] for p in per_seed]
    return {
        "left": left,
        "right": right,
        "delta_pp": delta_pp,
        "n_valid": n_valid,
        "per_seed": per_seed,
        "per_seed_pp": per_seed_pp,
        "wins_right": wins,
        "wins_left": losses,
        "ties": ties,
        "bounds_pp": sensitivity_bounds_pp(per_seed_pp, n_valid=n_valid),
        "denominator_note": "delta_pp uses N valid triplets; bounds_pp uses planned denominator 4",
    }


@dataclass(frozen=True)
class LocalAnalysis:
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return dict(self.payload)


def check_symmetry(turns: list[dict[str, Any]]) -> dict[str, Any]:
    """Protocol checks: deck, arm rotation, call order, stored vs recomputed match."""
    issues: list[str] = []
    dupes = detect_duplicate_keys(turns)
    if dupes:
        issues.append("duplicate_turn_keys")

    calls = [r.get("call") for r in turns]
    if calls != list(range(1, len(calls) + 1)):
        issues.append("call_sequence")

    arm_rotation_ok = True
    event_alignment_ok = True
    match_mismatch = 0
    for seed_index, seed in enumerate(SEEDS):
        expected_order = arm_order(seed_index)
        seed_turns = sorted(
            (r for r in turns if r.get("seed") == seed),
            key=lambda r: int(r.get("call") or 0),
        )
        arms_seen: list[str] = []
        for row in seed_turns:
            arm = row.get("arm")
            if arm not in ARMS:
                continue
            if arm not in arms_seen:
                arms_seen.append(arm)
        for arm in ARMS:
            rows = branch_rows(turns, seed, arm)
            if not rows:
                continue
            order = deck(seed)
            for row in rows:
                week = row.get("week")
                event_id = row.get("event_id")
                if not isinstance(week, int) or not isinstance(event_id, int):
                    event_alignment_ok = False
                    continue
                if week < 1 or week > 8:
                    event_alignment_ok = False
                    continue
                if order[week - 1] != event_id:
                    event_alignment_ok = False
                stored = row.get("match")
                recomputed = recompute_match(row)
                if recomputed is not None and stored is not None and stored != recomputed:
                    match_mismatch += 1
        if len(arms_seen) == 3 and tuple(arms_seen) != expected_order:
            arm_rotation_ok = False

        for arm in ARMS:
            rows = branch_rows(turns, seed, arm)
            if len(rows) > 1:
                weeks = [r.get("week") for r in rows]
                if weeks != sorted(weeks) or len(set(weeks)) != len(weeks):
                    issues.append(f"week_order_{seed}_{arm}")

    if not arm_rotation_ok:
        issues.append("arm_rotation")
    if not event_alignment_ok:
        issues.append("event_id_deck")
    if match_mismatch:
        issues.append("stored_match_drift")

    return {
        "ok": not issues and not dupes,
        "duplicate_keys": dupes,
        "match_mismatch_count": match_mismatch,
        "issues": issues,
    }


def _respect_check_snapshot(triplet: dict[str, Any]) -> dict[str, Any] | None:
    """Eval-phase respect event (one per triplet when week 5 is respect)."""
    seed = triplet["seed"]
    order = deck(seed)
    respect_week = next((w for w in CHECK_WEEKS if order[w - 1] in RESPECT_EVENT_IDS), None)
    if respect_week is None:
        return None
    out: dict[str, Any] = dict(seed=seed, week=respect_week, event_id=order[respect_week - 1])
    for arm in ARMS:
        rows = {r.get("week"): r for r in triplet.get("arms", {}).get(arm, [])}
        row = rows.get(respect_week)
        if row is None:
            out[arm] = None
            continue
        out[arm] = dict(
            action=_action(row),
            line=(row.get("response") or {}).get("line") if isinstance(row.get("response"), dict) else None,
            match=recompute_match(row),
        )
    return out


def _independent_results_check(
    triplets: list[dict[str, Any]],
    results: list[dict[str, Any]] | None,
) -> dict[str, Any] | None:
    if not results:
        return None
    drift: list[dict[str, Any]] = []
    by_seed = {t["seed"]: t for t in triplets}
    for item in results:
        seed = item.get("seed")
        tri = by_seed.get(seed)
        if tri is None:
            continue
        stored_scores = item.get("scores") or {}
        for arm in ARMS:
            ours = tri["scores"].get(arm)
            theirs = stored_scores.get(arm)
            if ours is None and theirs is None:
                continue
            if ours is None or theirs is None or abs(float(ours) - float(theirs)) > 1e-9:
                drift.append(dict(seed=seed, arm=arm, recomputed=ours, results_json=theirs))
    return dict(drift=drift, independent=True)


def analyze_local_turns(
    turns: list[dict[str, Any]],
    *,
    progress: dict[str, Any] | None = None,
    results: list[dict[str, Any]] | None = None,
) -> LocalAnalysis:
    symmetry = check_symmetry(turns)
    triplets: list[dict[str, Any]] = []
    skip_reasons: list[dict[str, Any]] = []

    for seed_index, seed in enumerate(SEEDS):
        scores: dict[str, float | None] = {}
        arms_data: dict[str, list[dict[str, Any]]] = {}
        reasons: list[str] = []
        for arm in ARMS:
            rows = branch_rows(turns, seed, arm)
            arms_data[arm] = rows
            s = score_check_fraction(rows) if len(rows) == 8 else None
            scores[arm] = s
            if len(rows) == 0:
                reasons.append(f"{arm}:missing")
            elif len(rows) < 8:
                reasons.append(f"{arm}:truncated_{len(rows)}")
            elif s is None:
                reasons.append(f"{arm}:invalid_weeks")
        valid = triplet_is_valid(scores)
        if not valid and reasons:
            skip_reasons.append(dict(seed=seed, reasons=reasons))
        tri = dict(
            seed=seed,
            arm_order=list(arm_order(seed_index)),
            scores=scores,
            valid=valid,
            arms=arms_data,
        )
        triplets.append(tri)

    n_valid = sum(1 for t in triplets if t["valid"])
    coverage = n_valid / PLANNED_TRIPLETS

    comparisons = {
        "B_minus_A": _pairwise_compare(triplets, "A", "B"),
        "B_minus_C": _pairwise_compare(triplets, "C", "B"),
        "A_minus_C": _pairwise_compare(triplets, "C", "A"),
    }
    respect_views = [r for r in (_respect_check_snapshot(t) for t in triplets) if r]

    condition_means: dict[str, float | None] = {}
    for arm in ARMS:
        vals = [t["scores"][arm] for t in triplets if t["valid"]]
        condition_means[arm] = sum(vals) / len(vals) if vals else None

    state: Literal["EMPTY", "PARTIAL", "COMPLETE"] = "EMPTY"
    if n_valid == PLANNED_TRIPLETS:
        state = "COMPLETE"
    elif n_valid > 0:
        state = "PARTIAL"

    journal_state = None
    reserved = None
    if progress:
        journal_state = progress.get("state")
        reserved = progress.get("reserved")
        if journal_state == "RUNNING":
            state = "PARTIAL" if turns else "EMPTY"

    warnings: list[str] = []
    if symmetry["issues"]:
        warnings.extend(symmetry["issues"])
    if symmetry["duplicate_keys"]:
        warnings.append("duplicate_turn_keys")
    results_check = _independent_results_check(triplets, results)
    if results_check and results_check["drift"]:
        warnings.append("results_json_drift")

    payload: dict[str, Any] = {
        "schema": SCHEMA_LOCAL_ANALYSIS,
        "protocol": PROTOCOL_VERSION,
        "independent": True,
        "planned_triplets": PLANNED_TRIPLETS,
        "n_valid": n_valid,
        "coverage": coverage,
        "status": state,
        "journal": dict(state=journal_state, reserved=reserved, turn_count=len(turns)),
        "triplets": [
            dict(
                seed=t["seed"],
                valid=t["valid"],
                arm_order=t["arm_order"],
                scores=t["scores"],
                per_seed_diff_B_minus_A_pp=(
                    100.0 * (t["scores"]["B"] - t["scores"]["A"])
                    if t["valid"]
                    else None
                ),
            )
            for t in triplets
        ],
        "comparisons": comparisons,
        "condition_means_check_weeks": condition_means,
        "respect_check_events": respect_views,
        "symmetry": symmetry,
        "skip_reasons": skip_reasons,
        "results_json_check": results_check,
        "expert_review": dict(status="UNREVIEWED", n_labeled=0, kappa=None),
        "warnings": warnings,
    }
    return LocalAnalysis(payload)


def analyze_local_directory(run_dir: Path) -> LocalAnalysis:
    run_dir = run_dir.resolve()
    turns_path = run_dir / "turns.jsonl"
    if not turns_path.is_file():
        raise FileNotFoundError(f"missing {turns_path.name}")
    turns = load_turns_jsonl(turns_path)
    progress = None
    progress_path = run_dir / "progress.json"
    if progress_path.is_file():
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
    results = None
    results_path = run_dir / "results.json"
    if results_path.is_file():
        results = json.loads(results_path.read_text(encoding="utf-8"))
    return analyze_local_turns(turns, progress=progress, results=results)


def write_local_analysis(
    local_dir: Path,
    *,
    run_root: Path | None = None,
) -> Path:
    """Write analyses/local.json under PF4 RUN (parent of local/)."""
    local_dir = local_dir.resolve()
    run_root = (run_root or local_dir.parent).resolve()
    analysis = analyze_local_directory(local_dir)
    out = run_root / "analyses" / "local.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(analysis.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp.replace(out)
    return out


__all__ = [
    "SCHEMA_LOCAL_ANALYSIS",
    "PROTOCOL_VERSION",
    "SEEDS",
    "ARMS",
    "deck",
    "arm_order",
    "target_for_event",
    "load_turns_jsonl",
    "detect_duplicate_keys",
    "recompute_match",
    "score_check_fraction",
    "triplet_is_valid",
    "sensitivity_bounds_pp",
    "check_symmetry",
    "analyze_local_turns",
    "analyze_local_directory",
    "write_local_analysis",
    "LocalAnalysis",
]