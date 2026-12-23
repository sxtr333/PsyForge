#!/usr/bin/env bash
# Полная офлайн+визуальная приёмка PF2 (запускать из корня репо).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${ROOT}/.venv/bin/python"
export DISPLAY="${DISPLAY:-:0}"
if [[ -z "${GODOT_BIN:-}" ]] && [[ -x $HOME/Downloads/Godot_v4.8-stable_linux.x86_64 ]]; then
  export GODOT_BIN=$HOME/Downloads/Godot_v4.8-stable_linux.x86_64
fi

echo "== unittest =="
"$PY" -m unittest discover -s tests -q

echo "== pf2_accept offline =="
"$PY" tools/pf2_accept.py --offline

echo "== mock objects e2e =="
rm -rf "${ROOT}/runs/gate-objects-mock"
"$PY" -m psyforge run --profile mock --seed 42 --scenario objects --out "${ROOT}/runs/gate-objects-mock"
"$PY" tools/pf2_visual_gate.py --out "${ROOT}/.pf2-local/gate-studio.png"

GODOT="$("$PY" -c 'from psyforge.godot import find_godot; print(find_godot())')"
"$GODOT" --headless --path "${ROOT}/PsyForgeWhite" -s verify_pf2.gd -- \
  "--session=${ROOT}/runs/gate-objects-mock/session.json" \
  "--spatial=${ROOT}/runs/gate-objects-mock/spatial.json"

echo "PF2 FULL CHECK OK"