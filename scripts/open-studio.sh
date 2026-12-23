#!/usr/bin/env bash
# Живое окно студии (эмоции: клик по фигуре → чип внизу / mood).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi
export PF_LOCAL_MODEL="${PF_LOCAL_MODEL:-qwen2.5:7b-instruct}"
if [[ -z "${GODOT_BIN:-}" ]] && [[ -x $HOME/Downloads/Godot_v4.8-stable_linux.x86_64 ]]; then
  export GODOT_BIN=$HOME/Downloads/Godot_v4.8-stable_linux.x86_64
fi
export DISPLAY="${DISPLAY:-:0}"
echo "Запуск студии (python -m psyforge studio), DISPLAY=$DISPLAY"
exec python -m psyforge studio