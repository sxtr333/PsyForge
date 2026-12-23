"""Quiet-hour series helpers; preserves psyforge.study definitions."""

from __future__ import annotations

from typing import Any

from pfkit.contracts import Pair

from psyforge import study


def summarize_with_swap_check(pairs: tuple[Pair, ...]) -> dict[str, Any]:
    """Primary summary plus AB swap sign check for valid pairs."""
    primary = study.summarize(pairs)
    flipped_delta_pp = _delta_pp_with_roles_swapped(pairs)
    primary["ab_swap_delta_pp"] = flipped_delta_pp
    if primary["delta_pp"] is None or flipped_delta_pp is None:
        primary["ab_swap_sign_ok"] = primary["delta_pp"] is None and flipped_delta_pp is None
    else:
        primary["ab_swap_sign_ok"] = (primary["delta_pp"] * flipped_delta_pp) <= 0
    return primary


def _delta_pp_with_roles_swapped(pairs: tuple[Pair, ...]) -> float | None:
    if not pairs:
        return None
    swapped = tuple(Pair(case=p.case, a=p.b, b=p.a) for p in pairs)
    return study.summarize(swapped)["delta_pp"]