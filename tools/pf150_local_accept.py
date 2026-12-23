#!/usr/bin/env python3
"""Verify real Qwen replay via the normal case launch and native X11 input."""
from __future__ import annotations

import argparse
import json
import struct
import sys
import tempfile
from pathlib import Path
from subprocess import TimeoutExpired

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from psyforge.pf4.pf150_local import load_local_v11
from psyforge.pf4.paths import latest_verified_run
from tools import pf150_accept as native
from tools.pf150_story_accept import PROBE as STORY_PROBE, WHEEL

PROBE = r'''extends "res://pf150_story_probe.gd"

func _checkpoint(id: String) -> bool:
	var rooms := []
	for i in range(2 if lab.together else 1):
		var room = lab.views[i].room
		var ep: Dictionary = lab._episode(room.branch, room.step_index())
		rooms.append({
			"arm": room.branch, "week": room.step_index() + 1,
			"event_id": ep.get("event_id"), "reply": lab.replies[i].text,
			"line": ep.get("response_text"), "action": ep.get("action"),
			"attempt_ref": ep.get("attempt_ref"), "partner": room.display_role(0),
			"valid": ep.get("valid"), "seconds": room.seconds,
		})
	await RenderingServer.frame_post_draw
	var directory := str(spec["capture"])
	if lab.root.get_texture().get_image().save_png(directory.path_join(id + ".png")) != OK:
		return _fail("cannot save capture " + id)
	var diagnostic := lab.panel_body.find_child("CoverageDiagnostic_A", true, false) as Label
	var actor := lab.panel_body.find_child("FocusedActorDetail", true, false) as Label
	print("LOCAL_STEP " + JSON.stringify({
		"id": id, "sid": lab.exp.id, "seed": lab.seed, "week": lab.step + 1,
		"frame": lab.step * 2 + (0 if lab.painted_event else 1),
		"playing": lab.playing, "can_play": not lab.play_button.disabled,
		"archive_diagnostic": diagnostic.text if diagnostic != null else null,
		"actor_detail": actor.text if actor != null and _rect(lab.panel_scroll).grow(1).encloses(_rect(actor)) else null,
		"rooms": rooms, "window": [lab.root.size.x, lab.root.size.y],
	}))
	return true

func _run() -> void:
	if lab.get_script() == null or lab.get_script().resource_path != MAIN:
		_fail("the actual lab_main was not loaded")
		return
	if not FileAccess.file_exists(OS.get_environment("PF150_PLAN")):
		_fail("missing native probe plan")
		return
	spec = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("PF150_PLAN")))
	for i in range(15):
		if is_instance_valid(lab.exp_select) and not lab.exp.is_empty():
			break
		await _frames()
	if not is_instance_valid(lab.exp_select):
		_fail("case UI was not launched")
		return
	await _frames(5)
	if not _native("focus", [DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE, lab.root.get_window_id())]):
		return
	print("PF150_ROUTE " + JSON.stringify({"script": lab.get_script().resource_path, "driver": DisplayServer.get_name()}))
	if lab.exp.id != "LOCAL-v1.1" or not lab.together \
			or lab.panel_tabs[lab.tab].text != "График" or not lab.local_coverage:
		_fail("first launch did not open the paired LOCAL-v1.1 coverage")
		return
	var caption := lab.panel_body.find_child("GraphTitle", true, false) as Label
	if caption == null or caption.text != "Покрытие ответов":
		_fail("coverage should not be titled as agreement with the answer key")
		return
	if not lab._compact_layout():
		var scoring := lab.panel_body.find_child("CoverageScoringLimits", true, false) as Label
		if scoring == null or not _rect(lab.panel_scroll).grow(1).encloses(_rect(scoring)) \
				or not scoring.text.contains("оценки человеком нет"):
			_fail("the displayed scores omit the visible human-evaluation caveat")
			return
	if not await _checkpoint("fresh-coverage"):
		return
	var last_cell := _button_in(lab.panel_body, "name", "CoverageCell_B_8")
	if last_cell == null:
		_fail("first launch omitted CoverageCell_B_8")
		return
	if not _rect(lab.panel_scroll).grow(1).encloses(_rect(last_cell)):
		_fail("first launch clipped the coverage grid: cell=%s panel=%s toolbar=%s" %
			[_rect(last_cell), _rect(lab.panel_scroll), _rect(lab.toolbar)])
		return
	var b6 := _button_in(lab.panel_body, "name", "CoverageCell_B_6")
	if b6 == null:
		_fail("B6 cell missing in initial coverage: %s tab=%s children=%s" % [lab.exp.id, lab.tab, lab.panel_body.get_children()])
		return
	if not await _clip_click(b6, true):
		return
	if not await _checkpoint("fresh-b06"):
		return
	if not await _story_action({"op": "actor", "value": [1, 1]}) or not await _checkpoint("actor-a06-reply"):
		return
	if not await _story_action({"op": "phase"}) or not await _checkpoint("actor-a06-situation"):
		return
	if not await _story_action({"op": "phase"}) or not await _story_action({"op": "tab", "value": "График"}):
		return
	if not await _click(lab.play_button) or not await _click(lab.play_button):
		return
	if not await _checkpoint("paused-b06"):
		return
	if not await _clip_click(_button_in(lab.panel_body, "text", "Кривые"), true):
		return
	caption = lab.panel_body.find_child("GraphTitle", true, false) as Label
	if caption == null or caption.text != "Совпадение с ключом":
		_fail("curves do not identify their metric")
		return
	var plot := _plot()
	if not is_instance_valid(plot):
		_fail("LOCAL curves plot not present after click")
		return
	var bounds: Rect2 = plot.call("_bounds")
	var plot_point := _rect(plot).position + Vector2(plot.call("_x", 6), bounds.get_center().y)
	if not _rect(lab.panel_scroll).has_point(plot_point):
		_fail("the active Week 7 point is clipped in the curves view")
		return
	if not await _click_at(plot_point) or not await _checkpoint("clicked-week07"):
		return
	if not await _option(lab.seed_select, "48002"):
		return
	if not await _clip_click(_button_in(lab.panel_body, "text", "Покрытие"), true):
		return
	if not await _clip_click(_button_in(lab.panel_body, "name", "CoverageCell_C_5"), true):
		return
	if not await _checkpoint("second-c05"):
		return
	if not await _option(lab.exp_select, "LOCAL-v1"):
		return
	if not is_instance_valid(_plot()):
		_fail("legacy plot is missing on first opening")
		return
	if not await _clip_click(_button_in(lab.panel_body, "text", "Покрытие"), true):
		return
	if not await _clip_click(_button_in(lab.panel_body, "name", "CoverageCell_A_2"), true):
		return
	if not _native("key", ["space"]):
		return
	await _frames()
	var diagnostic := lab.panel_body.find_child("CoverageDiagnostic_A", true, false) as Label
	if diagnostic == null:
		_fail("archived raw rejection is missing from Coverage")
		return
	if not await _scroll_to(diagnostic, true):
		return
	if not await _checkpoint("legacy-rejected-a02"):
		return
	lab.quit()
'''


def validate(states: dict[str, dict], size: list[int]) -> list[str]:
    errors = []
    exp = load_local_v11()
    episodes = {(e["seed"], e["arm"], e["step"]): e for e in exp["episodes"]}
    checks = [
        ("fresh-b06", 48001, 6, "B", "A", 11),
        ("paused-b06", 48001, 6, "B", "A", 10),
        ("clicked-week07", 48001, 7, "B", "A", 13),
        ("second-c05", 48002, 5, "C", "A", 9),
    ]
    for action, seed, week, left, right, frame in checks:
        got = states.get(action, {})
        if (got.get("sid"), got.get("seed"), got.get("week"), got.get("window"), got.get("playing")) != (
            "LOCAL-v1.1", seed, week, size, False
        ):
            errors.append(f"{action}: wrong source, seed, week, size, or playback state")
            continue
        # A software-rendered Xvfb can be slow. The pause must preserve the
        # sampled sub-turn position, regardless of which half was reached.
        if action != "paused-b06" and got.get("frame") != frame:
            errors.append(f"{action}: incorrect absolute frame")
        for room, arm in zip(got.get("rooms", []), (left, right)):
            ep = episodes[seed, arm, week]
            expected = (arm, week, ep["event_id"], ep["response_text"], ep["action"], ep["attempt_ref"], ep["partner"], True)
            actual = tuple(room.get(key) for key in ("arm", "week", "event_id", "line", "action", "attempt_ref", "partner", "valid"))
            if expected != actual:
                errors.append(f"{action}: replay differs from original attempt ({arm})")
            if action != "paused-b06" and not room.get("reply", "").endswith(ep["response_text"]):
                errors.append(f"{action}: visible reply differs from saved answer ({arm})")
        if len(got.get("rooms", [])) != 2:
            errors.append(f"{action}: both rooms were not visible")
        elif action == "paused-b06":
            times = [r["seconds"] - 25.0 for r in got["rooms"]]
            if not (0 <= times[0] < 4.8 and native.same_numeric_tree(*times)):
                errors.append(f"{action}: stopped at response endpoint or out of sync")
    right = episodes[48001, "A", 6]["response_text"]
    wrong = episodes[48001, "B", 6]["response_text"]
    history = episodes[48001, "A", 5]["response_text"]
    for action, frame in (("actor-a06-reply", 11), ("actor-a06-situation", 10)):
        state = states.get(action, {})
        detail = state.get("actor_detail") or ""
        in_reply = frame % 2 == 1
        if ((state.get("seed"), state.get("week"), state.get("frame"), state.get("playing")) != (48001, 6, frame, False)
                or not detail.startswith("A · Роман · условная поза:") or wrong in detail
                or ("Ранее в этой ветке: " + history) not in detail
                or (right in detail) != in_reply or ("\nДействие: уточнить\n" in detail) != in_reply):
            errors.append(f"{action}: clicked actor lacks the correct visible action, reply or branch history for this phase")
    old = states.get("legacy-rejected-a02", {})
    if not (old.get("sid") == "LOCAL-v1" and old.get("seed") == 47002 and old.get("week") == 2
            and old.get("playing") is False and old.get("can_play") is False
            and len(old.get("rooms", [])) == 2 and old["rooms"][0]["valid"] is False
            and "Нет ответа" in old["rooms"][0]["reply"] and {"arm", "event_id"} <= old["rooms"][1].keys()):
        errors.append("legacy-rejected-a02: archive gap not preserved or playback was allowed")
    archive = latest_verified_run()
    if archive is None:
        errors.append("legacy-rejected-a02: no original archive")
    else:
        rows = (json.loads(line) for line in (archive / "local/turns.jsonl").read_text(encoding="utf-8").splitlines())
        row = next((r for r in rows if (r["seed"], r["arm"], r["week"]) == (47002, "A", 2)), {})
        raw = row.get("raw")
        caption = f"A · Сырой ответ (диагностика) · {row.get('error')} · в тексте пустая note на учебном ходе"
        if not isinstance(raw, str) or old.get("archive_diagnostic") != f"{caption}\n{raw}":
            errors.append("legacy-rejected-a02: visible diagnosis did not reproduce the archived content")
        if raw and any(raw in room["reply"] for room in old.get("rooms", [])):
            errors.append("legacy-rejected-a02: raw diagnostic leaked into a replay reply")
    return errors


def run(size: str, out: Path) -> bool:
    with tempfile.TemporaryDirectory(prefix="pf150-local-view-") as directory:
        temp = Path(directory)
        project = native.make_probe_project(temp)
        settings = project / "project.godot"
        settings.write_text(settings.read_text(encoding="utf-8").replace(
            "*res://pf150_observer.gd", "*res://pf150_local_probe.gd",
        ), encoding="utf-8")
        (project / "pf150_story_probe.gd").write_text(STORY_PROBE, encoding="utf-8")
        (project / "pf150_local_probe.gd").write_text(PROBE, encoding="utf-8")
        wrapper, xinput, plan = (temp / name for name in ("engine", "input.py", "plan.json"))
        wrapper.write_text(native.WRAPPER, encoding="utf-8")
        wrapper.chmod(0o700)
        xinput.write_text(native.XINPUT.replace('elif op in ("click",', WHEEL + 'elif op in ("click",', 1),
                          encoding="utf-8")
        capture = temp / "captures"
        capture.mkdir()
        plan.write_text(json.dumps({"capture": str(capture)}), encoding="utf-8")
        env = {
            "GODOT_BIN": str(wrapper),
            "PF150_ENGINE": json.dumps([native.find_godot(), str(native.PROJECT), str(project)]),
            "PF150_PRIVATE_X11": "true", "PF150_PYTHON": sys.executable,
            "PF150_XINPUT": str(xinput), "PF150_PLAN": str(plan),
        }
        argv = ["xvfb-run", "-a", "-s", "-screen 0 2200x1300x24 -nolisten tcp",
                "env", *(f"{k}={v}" for k, v in env.items()),
                "./start-psyforge.sh", "case", "--story-save", str(temp / "unused-story"),
                "--resolution", size]
        try:
            proc = native.run_command(argv, temp, 60.0)
            stdout, code = proc.stdout, proc.returncode
        except TimeoutExpired as exc:
            stdout, code = exc.output or "", -1
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", "replace")
        states = {}
        for line in stdout.splitlines():
            if line.startswith("LOCAL_STEP "):
                value = json.loads(line.removeprefix("LOCAL_STEP "))
                states[value["id"]] = value
        dimensions = [int(n) for n in size.split("x")]
        errors = validate(states, dimensions)
        if code != 0:
            errors.append(f"The real Godot process returned {code}")
        for line in stdout.splitlines():
            if line.startswith(("ERROR:", "SCRIPT ERROR:", "PF150_BLOCKED")):
                errors.append(line)
        out.mkdir(parents=True, exist_ok=True)
        for path in capture.glob("*.png"):
            pixels = path.read_bytes()
            if (len(pixels) < 24 or pixels[:8] != b"\x89PNG\r\n\x1a\n"
                    or list(struct.unpack(">II", pixels[16:24])) != dimensions):
                errors.append(f"Invalid frame {path.name}")
            else:
                native.write_evidence(out / path.name, pixels)
        native.write_evidence(out / "godot.log", stdout.encode("utf-8"))
        native.write_evidence(out / "accept.json", json.dumps({
            "status": "PASS" if not errors else "FAIL", "size": size,
            "input": "native X11/XTest on private Xvfb, normal case launcher",
            "errors": errors, "steps": states,
        }, ensure_ascii=False, indent=2).encode("utf-8"))
        print(f"LOCAL replay {size}: {'PASS' if not errors else 'FAIL'}")
        for error in errors:
            print(f"  {error}", file=sys.stderr)
        return not errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=native.OUT / "local-accept")
    parser.add_argument("--resolution", action="append", choices=("850x620", "1152x720", "1920x1080"))
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to(native.OUT.resolve()):
        parser.error("--out must be inside runs/pf150-current")
    return int(not all([run(size, args.out / size) for size in args.resolution or ("1152x720", "1920x1080")]))


if __name__ == "__main__":
    raise SystemExit(main())
