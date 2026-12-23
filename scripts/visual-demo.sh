#!/usr/bin/env bash
# Рендер студии + матрица эмоций и открытие PNG (запускать из любой папки).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT_STUDIO="$ROOT/.pf2-local/studio-check.png"
OUT_MOOD="$ROOT/.pf2-local/mood-matrix"
mkdir -p "$(dirname "$OUT_STUDIO")" "$OUT_MOOD"

if [[ -z "${GODOT_BIN:-}" ]]; then
  if [[ -x $HOME/Downloads/Godot_v4.8-stable_linux.x86_64 ]]; then
    export GODOT_BIN=$HOME/Downloads/Godot_v4.8-stable_linux.x86_64
  else
    export GODOT_BIN="$(cd "$ROOT" && .venv/bin/python -c "from psyforge.godot import find_godot; print(find_godot())")"
  fi
fi

export DISPLAY="${DISPLAY:-:0}"
echo "ROOT=$ROOT"
echo "GODOT_BIN=$GODOT_BIN"
echo "DISPLAY=$DISPLAY"

"$GODOT_BIN" --path "$ROOT/PsyForgeWhite" -s render_check.gd -- "--out=$OUT_STUDIO"
"$GODOT_BIN" --path "$ROOT/PsyForgeWhite" -s render_mood_matrix.gd -- "--out-dir=$OUT_MOOD"

echo ""
echo "=== Готово ==="
echo "Студия:    $OUT_STUDIO"
echo "Эмоции:    $OUT_MOOD/mood-*.png"
ls -1 "$OUT_MOOD"/*.png 2>/dev/null || true

if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$OUT_STUDIO" >/dev/null 2>&1 &
  xdg-open "$OUT_MOOD/mood-тревога.png" >/dev/null 2>&1 &
  echo "Открыл studio-check и mood-тревога в просмотрщике."
else
  echo "Откройте файлы вручную в файловом менеджере."
fi