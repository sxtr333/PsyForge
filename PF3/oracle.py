"""Independent checks for synthetic object trials. No runtime or model imports.

Use with a projection of the validated terminal state, one row per paired case.
A production scorer must not call this oracle to generate its own answers.
"""

from math import hypot, isfinite


def _identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{field} must be a nonempty identifier without outer whitespace")
    return value


def _point(values: object, size: int, field: str) -> tuple[float, ...]:
    if not isinstance(values, (tuple, list)) or len(values) != size:
        raise ValueError(f"{field} expects {size} numbers")
    try:
        if all(type(x) in (float, int) and isfinite(x) for x in values):
            return tuple(float(x) for x in values)
    except OverflowError:
        pass
    raise ValueError(f"{field} expects finite numbers")


def score_objects(
    *,
    valid: bool,
    held_by: str | None,
    cube_xz: tuple[float, float],
    zones: dict[str, tuple[float, float, float]],
    allowed: list[str],
) -> int | None:
    """Check the final state. A profile's dialogue or strategy is never an input.

    Each zone supplies x, z, radius in metres. The centre of a released cube
    must lie in at least one mutually acceptable closed disk. Empty intersection
    of preferences means no acceptable destination. 'valid' refers to technical
    validity, including the absence of fallback. A legitimate refusal still
    counts as a valid trial and is evaluated on the same terminal state.
    Corrupt data raise even for a run with a known technical failure.
    """
    if type(valid) is not bool:
        raise ValueError("valid must be a boolean")
    if held_by is not None:
        _identifier(held_by, "held_by")
    x, z = _point(cube_xz, 2, "cube_xz")
    if not isinstance(zones, dict) or not zones:
        raise ValueError("zones must contain at least one disk")
    disks = {}
    for key, raw in zones.items():
        name = _identifier(key, "zone id")
        cx, cz, radius = _point(raw, 3, name)
        if radius <= 0:
            raise ValueError("zone radius must be positive")
        disks[name] = (cx, cz, radius)
    if not isinstance(allowed, list):
        raise ValueError("allowed must be a list of zone identifiers")
    targets = set()
    for zone in allowed:
        name = _identifier(zone, "allowed zone")
        if name not in disks or name in targets:
            raise ValueError("unknown or duplicate allowed zone")
        targets.add(name)
    if not valid:
        return None
    if held_by is not None:
        return 0
    for name in targets:
        cx, cz, radius = disks[name]
        if hypot(x - cx, z - cz) <= radius:
            return 1
    return 0


def aggregate(rows: list[dict]) -> dict:
    """Compute complete-pair rates and worst/best possible B−A on all cases.

    'bounds_pp' are sharp completion bounds for missing binary outcomes.
    They are not confidence intervals. Unknown halves independently range
    from zero to one. An empty batch gives [None, None] for these bounds.
    Branch outcomes must already be projected into exact 0, 1 or None.
    """
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")
    seen = set()
    wins_a = wins_b = ties = missing_a = missing_b = 0
    total_a = total_b = low = high = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not {"case_id", "a", "b"} <= row.keys():
            raise ValueError(f"row {index} requires case_id, a, b")
        key = _identifier(row["case_id"], "case_id")
        if key in seen:
            raise ValueError(f"duplicate case_id {key}")
        seen.add(key)
        a, b = row["a"], row["b"]
        for value in (a, b):
            if value is not None and (type(value) is not int or value not in (0, 1)):
                raise ValueError(f"invalid outcome for {key}")
        missing_a += a is None
        missing_b += b is None
        low += (0 if b is None else b) - (1 if a is None else a)
        high += (1 if b is None else b) - (0 if a is None else a)
        if a is None or b is None:
            continue
        total_a += a
        total_b += b
        wins_a += a > b
        wins_b += b > a
        ties += b == a
    n = len(rows)
    complete = wins_a + wins_b + ties
    return {
        "n_total": n,
        "n_valid": complete,
        "n_excluded": n - complete,
        "missing_a": missing_a,
        "missing_b": missing_b,
        "rate_a": total_a / complete if complete else None,
        "rate_b": total_b / complete if complete else None,
        "wins_a": wins_a,
        "wins_b": wins_b,
        "ties": ties,
        "delta_pp": 100 * (total_b - total_a) / complete if complete else None,
        "bounds_pp": [100 * low / n, 100 * high / n] if n else [None, None],
    }
