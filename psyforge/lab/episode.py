"""Episode directories and one-command replay hints."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def resolve_episode_dir(episode_id: str, runs_root: Path | None = None) -> Path:
    """Resolve episode_id to a run directory (quiet-{seed} or objects-{seed} or explicit name)."""
    base = runs_root or (ROOT / "runs")
    direct = base / episode_id
    if direct.is_dir() and (direct / "session.json").is_file():
        return direct
    if episode_id.startswith("quiet-"):
        alt = base / episode_id
        if alt.is_dir():
            return alt
    if episode_id.startswith("objects-"):
        alt = base / episode_id
        if alt.is_dir():
            return alt
    raise FileNotFoundError(f"episode not found under {base}: {episode_id}")


def episode_view_command(
    episode_id: str,
    *,
    runs_root: Path | None = None,
    viewer: str = "white",
    require_exists: bool = False,
) -> str:
    """Shell-safe replay command (no interpolation of user paths)."""
    base = runs_root or (ROOT / "runs")
    path = base / episode_id
    if require_exists:
        resolve_episode_dir(episode_id, runs_root)
    return f"python -m psyforge replay {path} --viewer {viewer} --view"