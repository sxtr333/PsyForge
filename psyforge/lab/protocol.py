"""Hypothesis protocol and fixed synthetic seed calendars (SPEC §6)."""

from __future__ import annotations

from typing import Any

# Twenty development seeds and twenty disjoint holdout seeds (offline mock only).
SYNTH_DEV_SEEDS: tuple[int, ...] = (
    101,
    203,
    307,
    409,
    503,
    601,
    709,
    811,
    907,
    1009,
    1103,
    1201,
    1301,
    1409,
    1507,
    1601,
    1709,
    1801,
    1901,
    2003,
)

HOLDOUT_SEEDS: tuple[int, ...] = (
    3001,
    3109,
    3203,
    3307,
    3401,
    3503,
    3607,
    3701,
    3803,
    3901,
    4001,
    4103,
    4201,
    4307,
    4409,
    4501,
    4603,
    4709,
    4801,
    4903,
)


def validate_seed_sets() -> None:
    dev = set(SYNTH_DEV_SEEDS)
    hold = set(HOLDOUT_SEEDS)
    if len(dev) != len(SYNTH_DEV_SEEDS) or len(hold) != len(HOLDOUT_SEEDS):
        raise ValueError("seed lists must not contain duplicates")
    overlap = dev & hold
    if overlap:
        raise ValueError(f"dev/holdout seeds overlap: {sorted(overlap)}")


def default_hypothesis(*, scenario: str = "objects") -> dict[str, Any]:
    """Recorded before opening the holdout calendar."""
    return {
        "scenario": scenario,
        "prediction": (
            "On mock holdout seeds, branch B reaches the shared floor zone with "
            "an unowned cube more often than branch A (B−A > 0 pp), without "
            "penalizing phrasing, pose, or strategy names."
        ),
        "world_rules": "objects-v1 synthetic «Общий стол»: shared reachable zone per seed; spatial reducer is authoritative.",
        "success_criterion": (
            "Binary: final accepted state — cube on floor (held_by=null) inside a zone "
            "allowed for both mother and brother. Extras: rejected-move share, replica count."
        ),
        "primary_metric": "delta_pp valid pairs only; null when no valid pairs.",
        "falsifier": "Mean B−A ≤ 0 on holdout with unchanged rules, or effect vanishes under AB-order control.",
        "not_claimed": "Not effectiveness of real therapy.",
    }


def control_experiments() -> tuple[dict[str, str], ...]:
    """Controls named in SPEC §6.3 (descriptions only; runners live in tests)."""
    return (
        {
            "id": "ab_order",
            "description": "Swap whether A or B is scored first; primary delta_pp must change sign under branch swap.",
        },
        {
            "id": "no_spatial_input",
            "description": "Same world seed with spatial cues stripped from agent prompt; compare outcomes separately.",
        },
        {
            "id": "alternate_world_rules",
            "description": "Rescore identical snapshots with an alternate zone rule to detect simulator-only shifts.",
        },
    )


validate_seed_sets()