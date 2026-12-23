#!/usr/bin/env bash
# Приёмка §8: headless Godot на сгенерированной session.json (P1#2 pf-review).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-godot}"
RUN_DIR="${1:-$ROOT/runs/demo42}"

if [[ ! -x "$GODOT_BIN" && "$GODOT_BIN" == godot ]]; then
  echo "GODOT_BIN не найден; укажите путь к Godot 4.x" >&2
  exit 127
fi

SESSION="$(readlink -f "$RUN_DIR/session.json")"
if [[ ! -f "$SESSION" ]]; then
  echo "Нет $SESSION — сначала: python -m psyforge run --profile mock --seed 42 --out $RUN_DIR" >&2
  exit 1
fi

"$GODOT_BIN" --headless --path "$ROOT/PsyForge3D" -s check.gd
"$GODOT_BIN" --headless --path "$ROOT/PsyForge3D" -s verify_replay.gd -- "--session=$SESSION"
echo "GODOT_HEADLESS OK: $SESSION"