"""Запуск Godot PsyForgeWhite без shell-интерполяции путей."""
from __future__ import annotations

from pathlib import Path

from psyforge.godot import launch_viewer


def launch_white(session_json: Path, spatial_json: Path | None = None) -> int:
    return launch_viewer(
        session_json.resolve(),
        viewer="white",
        spatial_path=spatial_json.resolve() if spatial_json is not None else None,
    )