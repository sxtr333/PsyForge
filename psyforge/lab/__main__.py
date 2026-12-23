"""Offline lab utilities: mock quiet series (SPEC §6)."""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from psyforge.lab.mock_series import run_mock_quiet_series
from psyforge.lab.protocol import SYNTH_DEV_SEEDS, validate_seed_sets


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m psyforge.lab")
    sub = parser.add_subparsers(dest="cmd", required=True)
    mq = sub.add_parser("mock-quiet", help="Run mock quiet pairs into out/quiet-{seed}")
    mq.add_argument("--out", type=Path, required=True)
    mq.add_argument("--limit", type=int, default=3, help="How many SYNTH_DEV_SEEDS to run")
    args = parser.parse_args()
    if args.cmd == "mock-quiet":
        validate_seed_sets()
        seeds = SYNTH_DEV_SEEDS[: max(1, args.limit)]
        pairs, summary = asyncio.run(run_mock_quiet_series(seeds, args.out))
        print(f"mock-quiet: {len(pairs)} runs in {args.out}, delta_pp={summary.get('delta_pp')}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())