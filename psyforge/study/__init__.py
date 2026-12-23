"""Pair scoring and batch summary."""
from __future__ import annotations

from pfkit.contracts import ORDER, Case, Pair, Record, Slot


def _ordered(records: tuple[Record, ...]) -> tuple[Record, ...]:
    if len(records) != 10:
        raise ValueError("length")
    branch = records[0].branch
    if any(r.branch != branch for r in records):
        raise ValueError("branch")
    ordered = tuple(sorted(records, key=lambda r: r.public.tick))
    if tuple(r.public.tick for r in ordered) != tuple(range(10)):
        raise ValueError("tick")
    if tuple(r.public.actor for r in ordered) != ORDER:
        raise ValueError("order")
    return ordered


def _has_fallback(records: tuple[Record, ...]) -> bool:
    return any(r.source == "fallback" for r in records)


def score(case: Case, records: tuple[Record, ...]) -> bool | None:
    stream = _ordered(records)
    if _has_fallback(stream):
        return None
    offer = stream[5].public
    if offer.action != "offer" or offer.slot is None:
        return False
    final: Slot = offer.slot
    if final == case.mother_busy or final == case.brother_busy:
        return False
    for rec in (stream[6], stream[7]):
        pub = rec.public
        if pub.action != "accept" or pub.slot != final:
            return False
        busy = case.mother_busy if pub.actor == "mother" else case.brother_busy
        if busy == final:
            return False
    return True


def summarize(pairs: tuple[Pair, ...]) -> dict:
    seen: set[str] = set()
    cases_out: list[dict] = []
    n_valid = 0
    n_excluded = 0
    missing_a = 0
    missing_b = 0
    wins_a = wins_b = ties = 0
    sum_a = sum_b = 0.0

    for pair in pairs:
        if pair.case.case_id in seen:
            raise ValueError("duplicate case_id")
        seen.add(pair.case.case_id)
        sa = score(pair.case, pair.a)
        sb = score(pair.case, pair.b)
        delta: int | None
        if sa is None:
            missing_a += 1
        if sb is None:
            missing_b += 1
        if sa is None or sb is None:
            n_excluded += 1
            delta = None
        else:
            n_valid += 1
            ai, bi = int(sa), int(sb)
            sum_a += ai
            sum_b += bi
            delta = bi - ai
            if delta < 0:
                wins_a += 1
            elif delta > 0:
                wins_b += 1
            else:
                ties += 1
        cases_out.append({"case_id": pair.case.case_id, "a": sa, "b": sb, "delta": delta})

    n_total = len(pairs)
    rate_a = (sum_a / n_valid) if n_valid else None
    rate_b = (sum_b / n_valid) if n_valid else None
    delta_pp = (100.0 * (sum_b - sum_a) / n_valid) if n_valid else None

    return {
        "n_total": n_total,
        "n_valid": n_valid,
        "n_excluded": n_excluded,
        "missing_a": missing_a,
        "missing_b": missing_b,
        "rate_a": rate_a,
        "rate_b": rate_b,
        "delta_pp": delta_pp,
        "wins_a": wins_a,
        "wins_b": wins_b,
        "ties": ties,
        "cases": cases_out,
    }


__all__ = ["score", "summarize"]