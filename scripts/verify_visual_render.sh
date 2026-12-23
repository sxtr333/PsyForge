#!/usr/bin/env bash
# Visual smoke: studio PNG + luma contrast gate (needs DISPLAY or xvfb).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/.pf2-local/studio-check.png"
mkdir -p "$(dirname "$OUT")"
GODOT_BIN="${GODOT_BIN:-$(python3 -c "from psyforge.godot import find_godot; print(find_godot())" 2>/dev/null || true)}"
if [[ -z "${GODOT_BIN:-}" ]]; then
  echo "Задайте GODOT_BIN или положите Godot 4.8 в стандартный путь." >&2
  exit 127
fi
export DISPLAY="${DISPLAY:-:0}"
"$GODOT_BIN" --path "$ROOT/PsyForgeWhite" -s render_check.gd -- "--out=$OUT"
echo "OK: $OUT"
if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$OUT" >/dev/null 2>&1 &
fi