#!/usr/bin/env bash
set -euo pipefail
PF4_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$PF4_DIR/.."
py=.venv/bin/python
if [[ ! -x "$py" ]]; then py=python3; fi
case "${1:-lab}" in
  lab) exec xdg-open "$PF4_DIR/demo/PsyForge_Lab.html" ;;
  view|check)
    bin="${GODOT_BIN:-}"
    if [[ -z "$bin" ]]; then
      bin="$(command -v godot4 || command -v godot || true)"
      [[ -n "$bin" ]] || bin=$HOME/Downloads/Godot_v4.8-stable_linux.x86_64
    fi
    if ! command -v "$bin" >/dev/null; then echo 'Укажите GODOT_BIN с путём к Godot 4.' >&2; exit 2; fi
    path="${2:-PF4/demo/scene-200000.json}"
    [[ -f "$path" ]] || { echo "Не найден $path" >&2; exit 2; }
    opt=()
    if [[ $1 == check ]]; then opt=(--headless --script res://check.gd); fi
    exec "$bin" --path "$PF4_DIR/room" "${opt[@]}" -- --session="$(realpath "$path")" ;;
  test) exec "$py" -B -m unittest discover -s PF4 -p 'test_*.py' -v ;;
  series)
    out="${2:-runs/pf4-ref-$(date +%Y%m%d-%H%M%S)}"
    "$py" -B PF4/engine.py "$out"
    "$py" -B PF4/render.py "$out"
    echo "$out/PsyForge_Lab.html" ;;
  pilot)
    out="${2:?Требуется новая папка для локального пилота}"
    "$py" -B PF4/pilot.py --local "$out"
    "$py" -B PF4/pilot_report.py "$out"
    echo "$out/report/index.html" ;;
  *) echo "lab | view [scene.json] | check [scene.json] | test | series [out] | pilot OUT" >&2; exit 2 ;;
esac
