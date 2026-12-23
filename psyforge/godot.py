"""Godot discovery and viewer launch for classic and White Studio."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find_godot() -> str:
    override = os.getenv("GODOT_BIN")
    if override:
        exe = shutil.which(os.path.expanduser(override)) or override
        if Path(exe).is_file() and os.access(exe, os.X_OK):
            return str(Path(exe).resolve())
    for name in ("godot4", "godot"):
        exe = shutil.which(name)
        if exe:
            probe = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=8)
            if probe.returncode == 0 and probe.stdout.strip().startswith("4."):
                return str(Path(exe).resolve())
    found: set[str] = set()
    for folder in (
        Path.home(),
        Path.home() / "Downloads",
        ROOT,
        Path("/opt"),
    ):
        if not folder.is_dir():
            continue
        for p in folder.glob("Godot_v4*-stable_linux.x86_64"):
            if p.is_file() and os.access(p, os.X_OK):
                found.add(str(p.resolve()))
    if len(found) == 1:
        return found.pop()
    if found:
        raise SystemExit("Найдено несколько Godot, задайте GODOT_BIN:\n" + "\n".join(sorted(found)))
    raise SystemExit("Godot 4 не найден. Укажите GODOT_BIN.")


def launch_viewer(
    session_path: Path,
    *,
    viewer: str = "white",
    spatial_path: Path | None = None,
    studio: bool = False,
) -> int:
    session_path = session_path.resolve()
    godot = find_godot()
    if viewer == "classic":
        project = ROOT / "PsyForge3D"
        args = [godot, "--path", str(project), f"--session={session_path}"]
    elif viewer == "white":
        project = ROOT / "PsyForgeWhite"
        if studio:
            # Студия без привязки к записи — иначе Godot уходит в replay и сбрасывает сцену.
            args = [godot, "--path", str(project), "--studio"]
        else:
            args = [godot, "--path", str(project), f"--session={session_path}"]
            sp = spatial_path
            if sp is None or not sp.is_file():
                sibling = session_path.parent / "spatial.json"
                if sibling.is_file():
                    sp = sibling
            if sp is not None and sp.is_file():
                args.append(f"--spatial={sp.resolve()}")
    else:
        raise SystemExit(f"Неизвестный viewer: {viewer}")
    return subprocess.run(args, cwd=ROOT).returncode


def launch_case(
    index_path: Path | None,
    *,
    scene_path: Path | None = None,
    headless: bool = False,
    capture_dir: Path | None = None,
    resolution: str | None = None,
    perf_out: Path | None = None,
    local_v11: Path | None = None,
    story_save: Path | None = None,
    pf5_chapter: str | None = None,
    pf5_save: Path | None = None,
    pf6_out: Path | None = None,
) -> int:
    import json
    import sys
    from tempfile import TemporaryDirectory

    from psyforge.pf4.lab_launch import make_launch_data, write_packaged_index

    if headless and (capture_dir or perf_out):
        raise SystemExit("PNG и FPS требуют графического запуска")
    if capture_dir and perf_out:
        raise SystemExit("Снимки и FPS запускаются отдельно")
    if resolution is not None and not re.fullmatch(r"[1-9]\d{2,3}x[1-9]\d{2,3}", resolution):
        raise SystemExit("Разрешение должно иметь вид 1152x720")
    if pf6_out is not None:
        from psyforge.pf6.bridge import launch as launch_pf6

        return launch_pf6(
            find_godot(),
            out=pf6_out,
            headless=headless,
            resolution=resolution,
            capture_dir=capture_dir,
        )
    if pf5_chapter is not None:
        from psyforge.pf5.bridge import launch

        return launch(find_godot(), chapter=pf5_chapter, headless=headless,
                      capture_dir=capture_dir, resolution=resolution, store=pf5_save)
    with TemporaryDirectory(prefix="psyforge-case-") as work:
        work_dir = Path(work)
        story_store = None
        if scene_path is None:
            from psyforge.pf4.pf150_story import DEFAULT_STORE

            story_store = (story_save or (work_dir / "story-forks" if capture_dir else DEFAULT_STORE)).resolve()
        if index_path is None:
            index_path = work_dir / "index.json"
            write_packaged_index(index_path)
        try:
            data = make_launch_data(index_path, scene_path, local_v11=local_v11, story_store=story_store)
            path = work_dir / "lab.json"
            path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SystemExit(f"Не удалось открыть case ({index_path}): {exc}") from exc
        args = [find_godot(), "--path", str(ROOT / "PsyForgeWhite"),
                "--script", "res://pf4_lab/lab_main.gd"]
        if headless:
            args.append("--headless")
        if resolution is not None:
            args.extend(["--resolution", resolution])
        args.extend(["--", f"--lab-data={path}"])
        if story_store is not None:
            args.extend([
                f"--story-python={sys.executable}",
                f"--story-save={story_store}",
            ])
        if headless:
            args.append("--verify=1")
        if capture_dir:
            capture_dir.mkdir(parents=True, exist_ok=True)
            args.append(f"--capture-dir={capture_dir.resolve()}")
        if perf_out:
            perf_out.parent.mkdir(parents=True, exist_ok=True)
            args.append(f"--perf-out={perf_out.resolve()}")
        return subprocess.run(args, cwd=ROOT).returncode


def launch_compare(
    compare_path: Path,
    *,
    headless: bool = False,
) -> int:
    import json

    compare_path = compare_path.resolve()
    bundle = json.loads(compare_path.read_text(encoding="utf-8"))
    session = None
    spatial = None
    for ref in bundle.get("objects", []):
        sess = ref.get("session")
        if sess and Path(sess).is_file():
            session = Path(sess)
            sp = ref.get("spatial")
            if sp and Path(sp).is_file():
                spatial = Path(sp)
            break
    godot = find_godot()
    project = ROOT / "PsyForgeWhite"
    args = [godot, "--path", str(project), f"--compare={compare_path}"]
    if session is not None:
        args.append(f"--session={session.resolve()}")
    if spatial is not None:
        args.append(f"--spatial={spatial.resolve()}")
    if headless:
        args.append("--headless")
    return subprocess.run(args, cwd=ROOT).returncode