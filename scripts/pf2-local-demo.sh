#!/usr/bin/env bash
# Один локальный прогон objects + headless verify (+ опционально --view).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SEED="${1:-17}"
OUT="${ROOT}/runs/local-objects-${SEED}"
rm -rf "$OUT"
PY="${ROOT}/.venv/bin/python"
export PF_LOCAL_MODEL="${PF_LOCAL_MODEL:-qwen2.5:7b-instruct}"
export DISPLAY="${DISPLAY:-:0}"

"$PY" -m psyforge run --profile local --seed "$SEED" --scenario objects --out "$OUT"
echo "Replay: $PY -m psyforge replay $OUT --viewer white --view"
"$PY" tools/pf2_visual_gate.py
GODOT="$("$PY" -c 'from psyforge.godot import find_godot; print(find_godot())')"
"$GODOT" --headless --path "${ROOT}/PsyForgeWhite" -s verify_pf2.gd -- \
  "--session=${OUT}/session.json" --spatial="${OUT}/spatial.json"
"$PY" tools/pf2_g3_gate.py "$OUT"
ln -sfn "$OUT" "${ROOT}/runs/local-objects-latest"
echo "LOCAL DEMO OK $OUT"