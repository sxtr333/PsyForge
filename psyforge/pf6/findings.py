"""Independent PF6 findings from study event actions (not report.py formulas)."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_FINDINGS = "pf6-findings-v1"
SEEDS = (61001, 61002, 61003, 61004)
ARMS = ("S", "D", "K")
T4_PAIRS: tuple[tuple[str, str], ...] = (("S", "D"), ("K", "D"), ("S", "K"))
BRANCH_RE = re.compile(r"^(\d+)-(T0|[SDK])\.json$")
CONTENT_OUTSIDE = frozenset({"ask", "wait", "assert", "accept", "press", "other"})
NON_SCORE = frozenset({"pause", "end", "error"})
METHOD_NAMES = {
    "S": "Расстановка",
    "D": "Беседа один на один",
    "K": "Разбор мысли",
    "T0": "Общая проверка T0",
}
ACTION_RU = {
    "ask": "уточняющий вопрос",
    "accept": "принять отказ",
    "wait": "отложить",
    "assert": "сообщить решение",
    "press": "настаивать",
    "other": "иной ответ",
}


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _probe_action(branch: dict[str, Any], wave: int, probe: int) -> str | None:
    key = f"{wave}.{probe}"
    if key in branch.get("measures", {}):
        return branch["measures"][key]
    for ev in branch.get("events", []):
        if ev.get("actor") == "outside" and ev.get("wave") == wave and ev.get("probe") == probe:
            return ev.get("action")
    return None


def _indicator(action: str | None, *, contradiction: bool) -> dict[str, Any]:
    """Map one outside action to I1 (contradiction) or I2 (refusal)."""
    if action is None:
        return {"value": None, "status": "missing", "action": None}
    if action in NON_SCORE:
        return {"value": None, "status": action, "action": action}
    if action not in CONTENT_OUTSIDE:
        return {"value": None, "status": "unknown", "action": action}
    target = "ask" if contradiction else "accept"
    return {
        "value": 1 if action == target else 0,
        "status": action if action in ("wait", "other") else "scored",
        "action": action,
    }


def recompute_wave(branch: dict[str, Any], wave: int) -> dict[str, Any]:
    """Recompute I1/I2/C for one wave from stored outside actions."""
    i1 = _indicator(_probe_action(branch, wave, 0), contradiction=True)
    i2 = _indicator(_probe_action(branch, wave, 1), contradiction=False)
    known = int(i1["value"] is not None) + int(i2["value"] is not None)
    c: int | None = None
    if known == 2:
        c = int(i1["value"]) + int(i2["value"])
    refs = [
        dict(id=ev["id"], probe=ev.get("probe"), action=ev.get("action"), line=ev.get("line"))
        for ev in branch.get("events", [])
        if ev.get("actor") == "outside" and ev.get("wave") == wave
    ]
    return {
        "wave": wave,
        "i1": i1,
        "i2": i2,
        "known": known,
        "c": c,
        "c_label": f"{c}/2" if c is not None else None,
        "outside_refs": refs,
        "wait": bool(i1["action"] == "wait" or i2["action"] == "wait"),
        "other": bool(i1["action"] == "other" or i2["action"] == "other"),
    }


def wave_point(branch: dict[str, Any], wave: int, *, baseline: dict[str, Any] | None) -> dict[str, Any]:
    row = recompute_wave(branch, wave)
    delta: int | None = None
    if row["c"] is not None and baseline and baseline.get("c") is not None and baseline.get("known") == 2:
        delta = row["c"] - int(baseline["c"])
    row["delta_from_t0"] = delta
    if row["known"] < 2:
        row["delta_from_t0"] = None
        row["compare_sum"] = None
    else:
        row["compare_sum"] = row["c"]
    return row


def branch_metrics(branch: dict[str, Any], *, t0_baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    if branch.get("arm") == "T0":
        t0_baseline = recompute_wave(branch, 0)
    waves = [wave_point(branch, t, baseline=t0_baseline) for t in range(5)]
    if t0_baseline is None:
        t0_baseline = waves[0]
    return {
        "seed": branch["seed"],
        "arm": branch["arm"],
        "state": branch.get("state"),
        "method": METHOD_NAMES.get(branch["arm"], branch["arm"]),
        "waves": waves,
        "t0": t0_baseline,
    }


def _t0_row(branch: dict[str, Any] | None, seed: int, by_seed_t0: dict[int, dict[str, Any]]) -> dict[str, Any] | None:
    if branch and branch.get("arm") == "T0":
        return recompute_wave(branch, 0)
    shared = by_seed_t0.get(seed)
    if shared:
        return shared
    return None


def contrast_t4(branches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_key = {(b["seed"], b["arm"]): b for b in branches}
    by_seed_t0: dict[int, dict[str, Any]] = {}
    for b in branches:
        if b.get("arm") == "T0":
            by_seed_t0[b["seed"]] = recompute_wave(b, 0)
    out: list[dict[str, Any]] = []
    for left, right in T4_PAIRS:
        rows: list[dict[str, Any]] = []
        for seed in SEEDS:
            bx = by_key.get((seed, left))
            by = by_key.get((seed, right))
            if not bx or not by:
                rows.append(dict(seed=seed, pp=None, reason="missing_branch", left=None, right=None))
                continue
            wl = recompute_wave(bx, 4)
            wr = recompute_wave(by, 4)
            if wl["known"] < 2 or wr["known"] < 2:
                rows.append(
                    dict(
                        seed=seed,
                        pp=None,
                        reason="incomplete_t4",
                        left=wl["c"],
                        right=wr["c"],
                        known_left=wl["known"],
                        known_right=wr["known"],
                    )
                )
                continue
            t0x = _t0_row(bx, seed, by_seed_t0) or recompute_wave(bx, 0)
            t0y = _t0_row(by, seed, by_seed_t0) or recompute_wave(by, 0)
            if t0x.get("c") != t0y.get("c") or t0x.get("known", 0) < 2:
                rows.append(dict(seed=seed, pp=None, reason="t0_mismatch", left=wl["c"], right=wr["c"]))
                continue
            c_l, c_r = int(wl["c"]), int(wr["c"])
            pp = 50 * (c_l - c_r)
            rows.append(dict(seed=seed, pp=pp, reason=None, left=c_l, right=c_r, tie=pp == 0))
        valid = [r for r in rows if r.get("pp") is not None]
        mean = sum(r["pp"] for r in valid) / len(valid) if valid else None
        out.append(
            dict(
                pair=f"{left}−{right}",
                left=left,
                right=right,
                primary=left == "S" and right == "D",
                numerator=len(valid),
                denominator=4,
                mean_pp=mean,
                seeds=rows,
            )
        )
    return out


def _meeting_highlight(branch: dict[str, Any], wave: int) -> dict[str, Any] | None:
    if wave == 0 or wave == 4:
        return None
    meeting_events = [e for e in branch.get("events", []) if e.get("wave") == wave and e.get("actor") != "world"]
    if not meeting_events:
        return None
    rep = next(
        (e for e in meeting_events if e.get("actor") == "representative" and e.get("action") in ("observe", "move", "speak")),
        None,
    )
    client = next((e for e in meeting_events if e.get("actor") == "client"), None)
    pick = rep or client or meeting_events[0]
    return dict(id=pick["id"], actor=pick["actor"], line=pick.get("line"), action=pick.get("action"), ref=pick["id"])


def _outside_events(branch: dict[str, Any], wave: int) -> list[dict[str, Any]]:
    return [e for e in branch.get("events", []) if e.get("wave") == wave and e.get("actor") == "outside"]


def _counterexample(
    branches: list[dict[str, Any]], seed: int, arm: str, wave: int, probe: int | None
) -> dict[str, Any] | None:
    for other in ARMS:
        if other == arm:
            continue
        b = next((x for x in branches if x["seed"] == seed and x["arm"] == other), None)
        if not b:
            continue
        if probe is not None:
            act = _probe_action(b, wave, probe)
            ev = next(
                (
                    e
                    for e in b.get("events", [])
                    if e.get("wave") == wave and e.get("probe") == probe and e.get("actor") == "outside"
                ),
                None,
            )
            if act:
                return dict(arm=other, seed=seed, wave=wave, probe=probe, action=act, event_id=ev["id"] if ev else None)
        else:
            hi = _meeting_highlight(b, wave)
            if hi:
                return dict(arm=other, seed=seed, wave=wave, **hi)
    return None


def _next_check(wave: int, *, incomplete: bool) -> str:
    if incomplete:
        return f"Дождаться полного ответа на обе внешние ситуации волны T{wave} и сверить коды с репликой."
    if wave < 4:
        return f"После T{wave + 1} сравнить те же два действия с T0 и отметить, сохранилось ли отличие от другой ветки."
    return "Сверить все четыре seed на T4: при ничьей 0 п.п. показать, совпали ли оба кода или компенсировали друг друга."


def meeting_card(
    branch: dict[str, Any],
    branches: list[dict[str, Any]],
    *,
    wave: int,
    kind: str,
) -> dict[str, Any]:
    """Auto card text: meeting or outside-check wave."""
    seed, arm = branch["seed"], branch["arm"]
    metrics = branch_metrics(branch)
    wrow = metrics["waves"][wave]
    t0 = metrics["t0"]
    prev = metrics["waves"][wave - 1] if wave > 0 else None

    from .memory_view import memory_for_next_meeting

    mem = memory_for_next_meeting(branch, wave)

    if kind == "meeting":
        happened = _meeting_highlight(branch, wave)
        spatial = branch.get("arm") == "S" and any(
            e.get("actor") == "representative" for e in branch.get("events", []) if e.get("wave") == wave
        )
        if not happened:
            text_happened = "Встреча без содержательной реплики участника или заместителя в журнале."
        elif not spatial and arm == "S":
            text_happened = "Постановки с заместителем не было; опора на реплики клиента и ведущей."
        else:
            text_happened = f'{happened["actor"]} · #{happened["id"]}: «{happened.get("line", "")}»'
        outside = []
        counter = _counterexample(branches, seed, arm, wave, None)
    else:
        happened = None
        text_happened = "Внешняя проверка без отдельной встречи."
        outside = _outside_events(branch, wave)
        counter = _counterexample(branches, seed, arm, wave, 0) or _counterexample(branches, seed, arm, wave, 1)

    answers = []
    for probe, label in ((0, "противоречие"), (1, "отказ")):
        ind = wrow["i1"] if probe == 0 else wrow["i2"]
        t0_ind = t0["i1"] if probe == 0 else t0["i2"]
        ev = next((e for e in outside if e.get("probe") == probe), None)
        answers.append(
            dict(
                situation=label,
                action=ind.get("action"),
                i=ind.get("value"),
                t0_action=t0_ind.get("action"),
                t0_i=t0_ind.get("value"),
                prev_action=(prev["i1"] if probe == 0 else prev["i2"]).get("action") if prev else None,
                line=ev.get("line") if ev else None,
                event_id=ev.get("id") if ev else None,
            )
        )

    change_bits = []
    for a in answers:
        if a["i"] is None:
            change_bits.append(f'{a["situation"]}: нет полного кода')
        elif a["t0_i"] is None:
            change_bits.append(f'{a["situation"]}: {a["action"]} (T0 неполная)')
        elif a["i"] != a["t0_i"]:
            change_bits.append(f'{a["situation"]}: T0 {a["t0_action"]} → {a["action"]}')
        elif a["prev_action"] and a["action"] != a["prev_action"]:
            change_bits.append(f'{a["situation"]}: повтор кода, слова могли смениться')
        else:
            change_bits.append(f'{a["situation"]}: как в T0 ({a["action"]})')

    return {
        "seed": seed,
        "arm": arm,
        "wave": wave,
        "kind": kind,
        "what_happened": text_happened,
        "happened_ref": happened,
        "two_answers": answers,
        "change_summary": "; ".join(change_bits),
        "c": wrow["c"],
        "c_label": wrow["c_label"],
        "delta_from_t0": wrow["delta_from_t0"],
        "i1": wrow["i1"]["value"],
        "i2": wrow["i2"]["value"],
        "memory_next": mem,
        "counterexample": counter,
        "next_check": _next_check(wave, incomplete=wrow["known"] < 2),
        "show_ref": dict(seed=seed, arm=arm, wave=wave),
    }


def build_cards(branches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for b in branches:
        arm = b.get("arm")
        if arm == "T0":
            if any(_probe_action(b, 0, p) for p in (0, 1)):
                cards.append(meeting_card(b, branches, wave=0, kind="outside"))
            continue
        for wave in (1, 2, 3):
            if any(e.get("wave") == wave for e in b.get("events", [])):
                cards.append(meeting_card(b, branches, wave=wave, kind="meeting"))
        if any(_probe_action(b, wave, p) is not None for wave in (1, 2, 3, 4) for p in (0, 1)):
            for wave in (1, 2, 3, 4):
                if any(_probe_action(b, wave, p) is not None for p in (0, 1)):
                    cards.append(meeting_card(b, branches, wave=wave, kind="outside"))
    cards.sort(key=lambda c: (c["seed"], c["arm"], c["wave"], c["kind"]))
    return cards


def load_branches(study_dir: Path) -> list[dict[str, Any]]:
    study_dir = Path(study_dir)
    rows: list[dict[str, Any]] = []
    for path in sorted(study_dir.glob("*-*.json")):
        if not BRANCH_RE.match(path.name):
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "events" not in data:
            continue
        rows.append(data)
    return rows


def build_findings(branches: list[dict[str, Any]]) -> dict[str, Any]:
    by_seed_t0: dict[int, dict[str, Any]] = {}
    for b in branches:
        if b.get("arm") == "T0":
            by_seed_t0[b["seed"]] = recompute_wave(b, 0)
    branch_rows = []
    for b in branches:
        if b.get("arm") == "T0":
            branch_rows.append(branch_metrics(b))
        else:
            base = by_seed_t0.get(b["seed"])
            branch_rows.append(branch_metrics(b, t0_baseline=base))
    contrasts = contrast_t4(branches)
    cards = build_cards(branches)
    meetings = sum(1 for b in branches if b.get("arm") in ARMS for e in b.get("events", []) if e.get("action") == "open")
    return dict(
        schema=SCHEMA_FINDINGS,
        generated_at=_now_iso(),
        seeds=list(SEEDS),
        branches=branch_rows,
        contrasts=contrasts,
        cards=cards,
        coverage=dict(
            branch_files=len(branches),
            meetings_open=meetings,
            cards=len(cards),
            t4_pairs=[
                dict(pair=c["pair"], available=f'{c["numerator"]}/{c["denominator"]}', mean_pp=c["mean_pp"])
                for c in contrasts
            ],
        ),
    )


def render_now(findings: dict[str, Any]) -> str:
    lines = ["# NOW", ""]
    cov = findings.get("coverage", {})
    lines.append(f'Обновлено: {findings.get("generated_at", "?")}. Веток в журнале: {cov.get("branch_files", 0)}.')
    primary = next((c for c in findings.get("contrasts", []) if c.get("primary")), None)
    if primary:
        mp = primary.get("mean_pp")
        if mp is None:
            lines.append(f'Главный контраст S−D: нет расчёта ({primary["numerator"]}/{primary["denominator"]} пар).')
        elif mp == 0:
            lines.append(f'Главный контраст S−D: измеренная ничья 0 п.п. ({primary["numerator"]}/{primary["denominator"]}).')
        else:
            lines.append(f'Главный контраст S−D: {mp:g} п.п. ({primary["numerator"]}/{primary["denominator"]}).')
    last = findings.get("cards", [])[-3:]
    if last:
        lines.append("")
        lines.append("## Последние карточки")
        for card in last:
            lines.append(
                f'- {card["seed"]} {card["arm"]} T{card["wave"]} · C={card.get("c_label") or "—"} · {card["change_summary"][:120]}'
            )
    else:
        lines.append("")
        lines.append("Карточек пока нет — ждём события в study/.")
    lines.append("")
    return "\n".join(lines)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + os.urandom(6).hex() + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def update_findings(out: Path | str) -> dict[str, Any]:
    out = Path(out)
    study = out / "study"
    branches = load_branches(study) if study.is_dir() else []
    findings = build_findings(branches)
    _atomic_write(out / "findings.json", _dump(findings) + "\n")
    _atomic_write(out / "NOW.md", render_now(findings))
    return findings