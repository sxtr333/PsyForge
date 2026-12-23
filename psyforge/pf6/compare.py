"""Align two PF6 arms by wave, situation and turn assignment (not wall_ms)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_SCHEMA = "pf6.compare/1"
_PAIR_LABELS = {("S", "D"): "S−D", ("K", "D"): "K−D", ("S", "K"): "S−K",
                ("D", "S"): "S−D", ("D", "K"): "K−D", ("K", "S"): "S−K"}

_KIND_ORDER = {"situation": 0, "open": 1, "meeting": 2, "close": 3, "outside": 4, "effect": 5}


def _study_dir(out: Path) -> Path:
    out = out.resolve()
    if (out / "plan.json").is_file() or list(out.glob("*-*.json")):
        return out
    nested = out / "study"
    if nested.is_dir():
        return nested
    return out


def _load_branch(folder: Path, seed: int, arm: str) -> dict[str, Any]:
    path = folder / f"{seed}-{arm}.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def _sort_key(key: tuple) -> tuple:
    wave = key[1]
    kind = key[2]
    tail = key[3] if len(key) > 3 else 0
    return wave, _KIND_ORDER.get(kind, 9), tail


def _sync_index(events: list[dict]) -> dict[tuple, dict]:
    out: dict[tuple, dict] = {}
    in_meeting = False
    slot = 0
    for event in events:
        wave = event["wave"]
        action = event["action"]
        actor = event["actor"]
        if action == "situation":
            key = ("wave", wave, "situation", event.get("probe", 0))
        elif action == "open":
            in_meeting = True
            slot = 0
            key = ("wave", wave, "open")
        elif action == "close":
            in_meeting = False
            key = ("wave", wave, "close")
        elif action == "effect":
            key = ("wave", wave, "effect", event.get("probe", 0))
        elif actor == "outside":
            key = ("wave", wave, "outside", event.get("probe", 0))
        elif in_meeting and actor in ("guide", "client", "representative"):
            key = ("wave", wave, "meeting", slot)
            slot += 1
        else:
            continue
        out[key] = event
    return out


def _ref(event: dict | None) -> dict | None:
    if event is None:
        return None
    return {
        "id": event["id"],
        "wave": event["wave"],
        "actor": event["actor"],
        "action": event["action"],
        "line": event["line"],
        "attempt": event.get("attempt"),
        "probe": event.get("probe"),
        "start_ms": event.get("start_ms"),
        "end_ms": event.get("end_ms"),
    }


def _classify(left: dict | None, right: dict | None) -> tuple[str, str | None]:
    if left is None or right is None:
        return "incomplete", "pair"
    la, ra = left["action"], right["action"]
    if la != ra:
        if left["actor"] == "outside" or right["actor"] == "outside":
            return "actions_diverged_outside", "action"
        return "actions_diverged_meeting", "action"
    if left["line"] != right["line"]:
        return "words_diverged", "line"
    return "same", None


def build_compare(seed: int, left_arm: str, right_arm: str, out: str | Path) -> dict[str, Any]:
    """Build timeline markers and divergence summary for one seed and arm pair."""
    folder = _study_dir(Path(out))
    left = _load_branch(folder, seed, left_arm)
    right = _load_branch(folder, seed, right_arm)
    left_ix, right_ix = _sync_index(left["events"]), _sync_index(right["events"])
    keys = sorted(set(left_ix) | set(right_ix), key=_sort_key)

    timeline: list[dict] = []
    incomplete_pairs: list[dict] = []
    first_divergence: dict[str, Any] | None = None
    return_to_same_action: dict[str, Any] | None = None
    saw_action_divergence = False
    any_difference = False

    for key in keys:
        le, re = left_ix.get(key), right_ix.get(key)
        marker_kind, layer = _classify(le, re)
        entry = {
            "sync_key": list(key),
            "marker": marker_kind,
            "left": _ref(le),
            "right": _ref(re),
        }
        timeline.append(entry)
        if marker_kind == "incomplete":
            incomplete_pairs.append({"sync_key": list(key), "left": le is not None, "right": re is not None})
            continue
        if marker_kind != "same":
            any_difference = True
        if first_divergence is None and marker_kind != "same":
            first_divergence = {
                "kind": marker_kind,
                "layer": layer,
                "sync_key": list(key),
                "left": _ref(le),
                "right": _ref(re),
            }
        if marker_kind in ("actions_diverged_outside", "actions_diverged_meeting"):
            saw_action_divergence = True
        decision_key = len(key) > 2 and key[2] in ("outside", "meeting")
        if (
            saw_action_divergence
            and return_to_same_action is None
            and decision_key
            and le is not None
            and re is not None
            and le["action"] == re["action"]
        ):
            return_to_same_action = {
                "sync_key": list(key),
                "action": le["action"],
                "left": _ref(le),
                "right": _ref(re),
                "words_still_differ": le["line"] != re["line"],
            }

    pair = _PAIR_LABELS.get((left_arm, right_arm), f"{left_arm}−{right_arm}")
    bundle: dict[str, Any] = {
        "schema": _SCHEMA,
        "seed": seed,
        "left_arm": left_arm,
        "right_arm": right_arm,
        "pair": pair,
        "left_source": f"{seed}-{left_arm}.json",
        "right_source": f"{seed}-{right_arm}.json",
        "sync": {
            "by": ["wave", "situation_or_turn"],
            "not_by": ["wall_ms", "start_ms"],
            "note": "Отсутствующий ответ не достраивается.",
        },
        "no_difference": not any_difference and not incomplete_pairs,
        "timeline": timeline,
        "first_divergence": first_divergence,
        "return_to_same_action": return_to_same_action,
        "incomplete_pairs": incomplete_pairs,
        "markers": [
            {
                "index": i,
                "marker": row["marker"],
                "sync_key": row["sync_key"],
                "left_event_id": (row["left"] or {}).get("id"),
                "right_event_id": (row["right"] or {}).get("id"),
            }
            for i, row in enumerate(timeline)
        ],
    }
    # Never write into study/ — report.gather globs *-*.json and would treat this as a branch.
    out_root = folder.parent if folder.name == "study" else folder
    dest_dir = out_root / "compare"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{seed}-{left_arm}-{right_arm}.compare.json"
    dest.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    bundle["path"] = str(dest)
    return bundle