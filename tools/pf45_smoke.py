#!/usr/bin/env python3
"""Offline PF4 Lab acceptance; the source RUN is never passed to `case`."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ERROR_LINE = re.compile(r"^\s*(?:(?:SCRIPT|USER|PARSE) )?ERROR:", re.MULTILINE)
NATIVE_OK = "PF4_LAB_OK "
PROBE_OK = "PF45_PROBE_OK"

# Extend the launched SceneTree only in scratch space, so the test exercises the
# real control callbacks rather than reimplementing how seeking or tabs work.
PROBE = r'''extends "res://pf4_lab/lab_main.gd"

func _labels(container: Node) -> String:
	var result := ""
	for child in container.get_children():
		if child is Label:
			result += child.text + "\n"
		result += _labels(child)
	return result

func _check(condition: bool, message: String) -> bool:
	if not condition:
		push_error("PF45 probe: " + message)
		quit(3)
	return condition

func _verify() -> void:
	if not _check(data.roman.id == "R-01" and data.published.id == "P-01" and data.observed.id == "P-01",
			"R-01 and P-01 must remain separate"):
		return
	var ran_graph := false
	for i in range(data.experiments.size()):
		if not _check(_select_experiment(i), "indexed experiment cannot be opened"):
			return
		var expected_seed: Variant = exp.get("default_seed")
		if not _check(expected_seed == null or seed == int(expected_seed), "preferred seed not selected"):
			return
		if not _check(n_steps > 1, "recording needs more than one step to verify seeking"):
			return
		if not together:
			_toggle_pair()
		_set_tab(1)
		var graph
		for child in panel_body.get_children():
			if child.get_script() == PLOT:
				graph = child
				break
		if not _check(graph != null, "graph tab has no plot"):
			return
		var bounds: Rect2 = graph._bounds()
		var event := InputEventMouseButton.new()
		event.button_index = MOUSE_BUTTON_LEFT
		event.pressed = true
		event.position = Vector2(bounds.end.x, bounds.get_center().y)
		graph._gui_input(event)
		var last := n_steps - 1
		if not _check(step == last and views[0].room.step_index() == last
				and views[1].room.step_index() == last and views[0].room.branch != views[1].room.branch,
				"graph click did not seek both distinct rooms to the same event"):
			return
		for slot in range(arm_select.item_count):
			if arm_select.get_item_text(slot) == "C":
				arm_select.select(slot)
				arm_select.item_selected.emit(slot)
				if not _check(arm == "C" and views[0].room.branch == "C" and step == last,
						"switching to C did not preserve the selected graph event"):
					return
				break
		ran_graph = true
		if exp.origin == "ollama" and int(exp.get("complete_triplets", 0)) == 0:
			if not _check(exp.get("delta_ba") == null and "не оценено" in _labels(panel_body),
					"missing LOCAL results were not communicated as unestimated"):
				return
			for points in exp.get("weekly", {}).values():
				for point in points:
					if not _check(point == null, "absent LOCAL triplet became a chart measurement"):
						return
		_toggle_pair()
		if not _check(not right.visible and not reply_cards[1].visible, "single-view toggle left a second pane"):
			return
		_set_tab(0)
		if not _check("R-01" in _labels(panel_body) and "P-01" not in _labels(panel_body),
				"Roman map does not show the expected fictional case"):
			return
		_set_tab(2)
		if not _check("P-01" in _labels(panel_body) and "R-01" not in _labels(panel_body),
				"publication panel does not show the expected published case"):
			return
		# The published tab may retain its previous view across experiments.
		if document_card:
			for child in panel_body.get_children():
				if child is Button and "Опубликованные точки" in child.text:
					child.pressed.emit()
					break
		var count := 0
		for child in panel_body.get_children():
			if child.get_script() == PLOT:
				count += 1
				if not _check(child.ticks.size() == 3 and not child.scale_percent,
						"P-01 must show three documented points, not fictional week percentages"):
					return
		if not _check(count > 0 and count == data.observed.series.size(), "published measures are missing"):
			return
		for child in panel_body.get_children():
			if child is Button and "Карта сведений P-01" in child.text:
				child.pressed.emit()
				break
		if not _check(document_card and "DOI" in _labels(panel_body) and "Неизвестно:" in _labels(panel_body),
				"published map lacks provenance or explicitly unknown facts"):
			return
		_set_tab(3)
		if not _check("только выбранная ветка" in _labels(panel_body), "memory pane lacks branch attribution"):
			return
	if not _check(ran_graph, "no experiments were exercised"):
		return
	print("PF45_PROBE_OK")
	quit()
'''


class SmokeFailure(ValueError):
    """The launch did not establish the expected acceptance evidence."""


def require(condition: Any, reason: str) -> None:
    if not condition:
        raise SmokeFailure(reason)


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def read_object(path: Path) -> dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (OSError, ValueError) as exc:
        raise SmokeFailure(f"{path}: {exc}") from exc
    require(isinstance(obj, dict), f"{path}: expected a JSON object")
    return obj


def inspect_index(run: Path) -> dict[str, Any]:
    """Confirm we inspect the original RUN, not an index rebuilt in its copy."""
    doc = read_object(run / "index.json")
    require(doc.get("schema") == "pf4-index-v1", "unsupported RUN index schema")
    experiments = doc.get("experiments")
    require(isinstance(experiments, list) and experiments, "RUN has no indexed experiments")
    ids = set()
    for exp in experiments:
        require(isinstance(exp, dict), "invalid index experiment")
        key = exp.get("id")
        require(isinstance(key, str) and key and key not in ids, "invalid or duplicate experiment id")
        ids.add(key)
        paths = exp.get("artifacts", {})
        require(isinstance(paths, dict), f"{key}: invalid artifacts")
        for label, rel in paths.items():
            if rel is None:
                continue
            require(isinstance(rel, str) and rel, f"{key}/{label}: invalid artifact path")
            path = Path(rel)
            resolved = (run / path).resolve()
            require(
                not path.is_absolute() and ".." not in path.parts and resolved.is_relative_to(run),
                f"{key}/{label}: artifact leaves RUN: {rel!r}",
            )
            require(resolved.exists(), f"{key}/{label}: missing artifact {rel!r}")
    require(doc.get("status"), "RUN index has no status")
    return doc


def copy_run(source: Path, parent: Path) -> Path:
    # Do not dereference links to production files in a writable temp fixture.
    for path in source.rglob("*"):
        require(not path.is_symlink(), f"refusing to copy RUN symlink: {path}")
    result = parent / source.name
    return shutil.copytree(source, result)


def child_env(temp: Path) -> dict[str, str]:
    return {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": str(temp),
        "XDG_DATA_HOME": str(temp / "data"),
        "XDG_CONFIG_HOME": str(temp / "config"),
        "XDG_CACHE_HOME": str(temp / "cache"),
        # `start-psyforge.sh` uses the project's venv when present. Ensure
        # `python` also resolves in environments using a different virtualenv.
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", ""))),
    }


def launch(
    run: Path, temp: Path, timeout: float, *extra: str
) -> subprocess.CompletedProcess[str]:
    cmd = [str(ROOT / "start-psyforge.sh"), "case", "--run", str(run), "--headless", *extra]
    return run_command(cmd, temp, timeout)


def run_command(cmd: list[str], temp: Path, timeout: float) -> subprocess.CompletedProcess[str]:
    with subprocess.Popen(
        cmd,
        cwd=ROOT,
        env=child_env(temp),
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as proc:
        try:
            output, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # The shell delegates to Python, which starts Godot as a child.
            # Terminate the whole group if an old viewer never quits.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.communicate()
            raise
        return subprocess.CompletedProcess(cmd, proc.returncode, output)


def run_native_probe(run: Path, temp: Path, timeout: float) -> None:
    from psyforge.godot import find_godot
    from psyforge.pf4.lab_launch import make_launch_data

    script = temp / "pf45_probe.gd"
    script.write_text(PROBE, encoding="utf-8")
    payload = temp / "pf45_probe.json"
    payload.write_text(
        json.dumps(make_launch_data(run / "index.json"), ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    proc = run_command(
        [find_godot(), "--headless", "--path", str(ROOT / "PsyForgeWhite"),
         "--script", str(script), "--", f"--lab-data={payload}", "--verify=1"],
        temp, timeout,
    )
    print(proc.stdout, end="")
    require(
        proc.returncode == 0 and not ERROR_LINE.search(proc.stdout) and PROBE_OK in proc.stdout.splitlines(),
        "native UI probe failed; see Graph/Map/P-01/Memory diagnostics above",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path, help="existing RUN, opened read-only")
    parser.add_argument("--timeout", type=float, default=25.0, help="headless launch timeout in seconds")
    args = parser.parse_args(argv)
    if not 0 < args.timeout < float("inf"):
        parser.error("--timeout must be positive and finite")
    try:
        source = args.run.resolve(strict=True)
        index = inspect_index(source)
        with tempfile.TemporaryDirectory(prefix="pf45-smoke-") as work:
            temp = Path(work)
            run = copy_run(source, temp)
            proc = launch(run, temp, args.timeout)
            print(proc.stdout, end="")
            check_native_output(proc, index=index)
            run_native_probe(run, temp, args.timeout)
            bad_scene = temp / "invalid scene.json"
            bad_scene.write_text('{"roles": [', encoding="utf-8")
            invalid = launch(run, temp, args.timeout, "--scene", str(bad_scene))
            require(invalid.returncode != 0, f"invalid explicit scene was accepted:\n{invalid.stdout}")
        print(f"PF45 SMOKE OK ({source.name}: {index['status']}; headless only)")
        return 0
    except (SmokeFailure, OSError, subprocess.TimeoutExpired) as exc:
        print(f"PF45 SMOKE FAIL: {exc}", file=sys.stderr)
        return 1


def check_native_output(
    proc: subprocess.CompletedProcess[str], *, index: dict[str, Any] | None = None
) -> dict[str, Any]:
    require(proc.returncode == 0, f"headless launch exited {proc.returncode}")
    require(not ERROR_LINE.search(proc.stdout), "Godot reported a runtime or script error")
    diagnostics = [line.removeprefix(NATIVE_OK) for line in proc.stdout.splitlines()
                   if line.startswith(NATIVE_OK)]
    require(
        len(diagnostics) == 1,
        "missing native PF4 Lab diagnostic or reported more than once; an exit code alone is not a pass",
    )
    try:
        report = json.loads(diagnostics[0], object_pairs_hook=_unique_pairs)
    except ValueError as exc:
        raise SmokeFailure(f"invalid native diagnostic JSON: {exc}") from exc
    require(isinstance(report, dict), "native diagnostic is not an object")
    require(report.get("roman") == "Роман", "native diagnostic did not identify Roman")
    require(isinstance(report.get("experiment"), str), "native diagnostic lacks experiment id")
    if index is not None:
        require(report["experiment"] in {exp["id"] for exp in index["experiments"]},
                "native diagnostic selected an experiment outside the index")
    require(type(report.get("seed")) is int and report["seed"] >= 0, "native diagnostic lacks a seed")
    step = report.get("step")
    require(type(step) is int and step >= 1, "native diagnostic lacks a positive step")
    require(report.get("frame_from") == 2 * (step - 1), "native frame does not match the reported step")
    arms = report.get("branches")
    require(isinstance(arms, list) and all(arm in ("A", "B", "C") for arm in arms)
            and len(arms) == len(set(arms)) and {"A", "B"}.issubset(arms),
            "native diagnostic did not load distinct A and B branches")
    return report


if __name__ == "__main__":
    raise SystemExit(main())
