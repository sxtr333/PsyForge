#!/usr/bin/env bash
# Headless PF2 replay: v1 session and optional v2 spatial.json (PsyForgeWhite).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-}"

if [[ -z "$GODOT_BIN" ]]; then
  GODOT_BIN="$(python3 -c "from psyforge.godot import find_godot; print(find_godot())" 2>/dev/null || true)"
fi
if [[ -z "$GODOT_BIN" || ! -x "$GODOT_BIN" ]]; then
  echo "GODOT_BIN не найден" >&2
  exit 127
fi

RUN_DIR="${1:-$ROOT/runs/demo42}"
SESSION="$(readlink -f "$RUN_DIR/session.json")"
SPATIAL="$RUN_DIR/spatial.json"

"$GODOT_BIN" --headless --path "$ROOT/PsyForgeWhite" -s verify_pf2.gd -- "--session=$SESSION"
if [[ -f "$SPATIAL" ]]; then
  "$GODOT_BIN" --headless --path "$ROOT/PsyForgeWhite" -s verify_pf2.gd -- "--session=$SESSION" "--spatial=$(readlink -f "$SPATIAL")"
fi
echo "PF2_HEADLESS OK: $SESSION"