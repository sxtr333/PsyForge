#!/usr/bin/env python3
"""Reproduce the v1.1 request hashes and outcomes from the local journal only."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from psyforge.pf4.pf150_local import ARMS, DEFAULT_LOCAL_DIR, SEEDS, load_local_v11

ARCHIVE = ROOT / "runs/pf4-20261213-182300/local"


def audit(directory: Path = DEFAULT_LOCAL_DIR, archive: Path = ARCHIVE) -> dict:
    # The shipped standalone runner imports its adjacent `work.py` by name.
    # Bind that name for the import only. This never runs the CLI or transport.
    with patch.dict(sys.modules, {"work": importlib.import_module("PF150.work")}):
        runner = importlib.import_module("PF150.local")
    exp = load_local_v11(directory)
    if exp["status"] in ("NOT_STARTED", "INVALID_PLAN"):
        raise ValueError(f"Недоступен план: {exp['status']}")
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    profile = runner.p.load_profile()
    diag = runner.diagnose(archive)
    if plan["previous_hash"] != diag["previous_hash"] or diag["reserved"] > plan["previous"]:
        raise ValueError("Исходный архив не соответствует плану")
    if runner.p.digest(profile) != plan["profile_sha"]:
        raise ValueError("Профиль Романа не соответствует плану")
    if hashlib.sha256(Path(runner.__file__).read_bytes()).hexdigest() != plan["code"]:
        raise ValueError("Исполняемый протокол не соответствует плану")
    episodes = {(e["seed"], e["arm"], e["step"]): e for e in exp["episodes"]}
    verified = []
    for i, seed in enumerate(SEEDS):
        for arm in ARMS[i:] + ARMS[:i]:
            history = []
            for step in range(1, 9):
                ep = episodes[seed, arm, step]
                for attempt in ep["attempts"]:
                    req = runner.request(profile, arm, seed, step - 1, ep["event_id"], history, attempt["attempt"])
                    digest = runner.p.digest(req)
                    if digest != attempt["request_sha"]:
                        raise ValueError(f"Хеш запроса не сходится: {attempt['attempt_ref']}")
                    if attempt["call"] != len(verified) + 1:
                        raise ValueError("Нарушена последовательность: " + attempt["attempt_ref"])
                    verified.append({
                        "attempt": attempt["attempt_ref"], "sha256_request": digest,
                        "status": attempt["state"], "seed": seed, "arm": arm, "step": step,
                        "event_id": ep["event_id"],
                    })
                if ep["valid"]:
                    history.append({"event": ep["prompt_visible"], "line": ep["response_text"], "note": ep["note"]})
    examples = []
    for seed, step in ((48001, 6), (48001, 7), (48002, 5)):
        cells = [episodes[seed, arm, step] for arm in ARMS]
        if all(ep["valid"] for ep in cells):
            examples.append({
                "seed": seed, "step": step, "event": cells[0]["prompt_visible"], "partner": cells[0]["partner"],
                "arms": [{key: ep[key] for key in ("arm", "action", "response_text", "match", "attempt_ref")}
                         for ep in cells],
            })
    counted = len(verified)
    reserved = exp["counters"]["reserved"]
    status = exp["status"]
    return {
        "status": "PASS" if status == "COMPLETE" and counted == reserved and not exp["warnings"] else "PARTIAL",
        "runner_status": status, "model": plan["model"], "model_digest": plan["digest"],
        "archive_reserves": diag["reserved"], "prior_reserves_in_plan": plan["previous"],
        "v11_reserves": reserved, "verified_request_hashes": counted,
        "total_reserves": plan["previous"] + reserved if reserved is not None else None,
        "accepted": exp["valid_calls"], "complete_triplets": exp["complete_triplets"],
        "scores": exp["comparison"], "warnings": exp["warnings"], "examples": examples,
        "attempts": verified, "scope": "Офлайн реконструкция из журналов, не сетевой запрос и не оценка пользы",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, default=DEFAULT_LOCAL_DIR)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.local, args.archive)
        if args.out:
            with args.out.open("x", encoding="utf-8") as handle:
                json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.write("\n")
    except (OSError, ValueError, KeyError) as exc:
        print(f"PF150 provenance FAIL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({key: value for key, value in result.items() if key not in ("attempts", "examples")},
                     ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
