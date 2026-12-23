#!/usr/bin/env bash
# G7: PNG из Godot 1152x720 и 1920x1080 (SPEC §5).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SESSION="${1:-$ROOT/runs/gate-objects-mock/session.json}"
SPATIAL="${2:-$ROOT/runs/gate-objects-mock/spatial.json}"
OUT="${ROOT}/runs/pf2-captures/g7-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
export DISPLAY="${DISPLAY:-:0}"
if [[ -z "${GODOT_BIN:-}" ]] && [[ -x $HOME/Downloads/Godot_v4.8-stable_linux.x86_64 ]]; then
  export GODOT_BIN=$HOME/Downloads/Godot_v4.8-stable_linux.x86_64
fi
GODOT="$("$ROOT/.venv/bin/python" -c 'from psyforge.godot import find_godot; print(find_godot())')"

for size in 1152x720 1920x1080; do
  echo "Capture $size -> $OUT"
  "$GODOT" --path "$ROOT/PsyForgeWhite" --resolution "$size" -s capture_pf2.gd -- \
    "--session=$SESSION" \
    "--spatial=$SPATIAL" \
    "--capture-dir=$OUT" \
    "--label=$size"
done

echo "G7 captures in $OUT"
ls -1 "$OUT"/*.png