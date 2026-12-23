#!/usr/bin/env bash
# Лаборатория по умолчанию. show открывает прежний просмотрщик.
set -euo pipefail
cd "$(dirname "$0")"
if [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi
export PF_LOCAL_MODEL="${PF_LOCAL_MODEL:-qwen2.5:14b-instruct}"
if [[ -z "${GODOT_BIN:-}" ]] && [[ -x $HOME/Downloads/Godot_v4.8-stable_linux.x86_64 ]]; then
  export GODOT_BIN=$HOME/Downloads/Godot_v4.8-stable_linux.x86_64
fi
if [[ $# -eq 0 || "$1" == "studio" || ( "$1" == "case" && $# -eq 1 ) ]]; then
  if [[ $# -gt 0 ]]; then shift; fi
  exec python3 -m psyforge.studio "$@"
fi
if [[ "$1" == "compare" ]]; then
  shift
  exec python3 -m psyforge compare "$@"
fi
if [[ "$1" == "case" ]]; then
  shift
  exec python3 -m psyforge case "$@"
fi
if [[ -d "$1" ]]; then
  exec python3 -m psyforge replay "$1" --viewer white --view
fi
exec python3 -m psyforge "$@"