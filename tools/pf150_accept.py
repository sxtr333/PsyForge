#!/usr/bin/env python3
"""Verify REF through the case launcher, native X11 input, and the live Godot UI.

The archive and project are copied into scratch. A scratch-only autoload observes
the unmodified lab_main SceneTree and drives a private Xvfb display with XTest.
It does not replace the entry script, call GUI handlers, or emit control signals.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from psyforge.godot import find_godot
from tools.pf45_smoke import ERROR_LINE, SmokeFailure, copy_run, read_object, require, run_command

ARCHIVE = ROOT / "runs/pf4-20261213-182300"
OUT = ROOT / "runs/pf150-current"
MAIN = "res://pf4_lab/lab_main.gd"
PROJECT = ROOT / "PsyForgeWhite"
SEED = 200000
WEEK_LINE = re.compile(r"^Неделя\s+(\d+)\s*/\s*")
POS_TOL, YAW_TOL = 0.02, 1.0
PLAN = "Предлагаю через час сверить расписание. Подойдёт?"
LISTEN = "Продолжай, я дослушаю."

OBSERVER = r'''extends Node

const MAIN := "res://pf4_lab/lab_main.gd"
const PLOT := preload("res://pf4_lab/plot.gd")
var lab: SceneTree
var spec: Dictionary

func _ready() -> void:
	lab = get_tree()
	call_deferred("_run")

func _fail(message: String) -> bool:
	print("PF150_BLOCKED " + message)
	lab.quit(3)
	return false

func _frames(count := 2) -> void:
	for i in range(count):
		await lab.process_frame

func _native(op: String, values: Array) -> bool:
	var args := PackedStringArray([OS.get_environment("PF150_XINPUT"), op])
	for value in values:
		args.append(str(value))
	var out := []
	var code := OS.execute(OS.get_environment("PF150_PYTHON"), args, out, true)
	return code == 0 or _fail("native %s failed: %s" % [op, str(out)])

func _rect(node: Control) -> Rect2:
	return node.get_global_transform_with_canvas() * Rect2(Vector2.ZERO, node.size)

func _screen(local: Vector2) -> Vector2:
	var origin := DisplayServer.window_get_position(lab.root.get_window_id())
	return Vector2(origin) + lab.root.get_final_transform() * local

func _click_at(local: Vector2) -> bool:
	var pos := _screen(local)
	if not _native("click", [roundi(pos.x), roundi(pos.y)]):
		return false
	await _frames()
	return true

func _click(control: Control) -> bool:
	if not is_instance_valid(control) or not control.is_visible_in_tree() or control.size == Vector2.ZERO:
		return _fail("control unavailable for native click")
	return await _click_at(_rect(control).get_center())

func _option(control: OptionButton, text: String) -> bool:
	var target := -1
	for i in range(control.item_count):
		if control.get_item_text(i) == text:
			target = i
			break
	if target < 0:
		return _fail("option not found: " + text)
	if control.selected == target:
		return true
	if not await _click(control):
		return false
	var popup := control.get_popup()
	if not popup.visible:
		return _fail("native mouse click did not open popup for " + text)
	for i in range(control.item_count + 1):
		if popup.get_focused_item() == target:
			if not _native("key", ["Return"]):
				return false
			await _frames()
			return (control.selected == target and not popup.visible) or _fail("native Enter did not select " + text)
		# Walk from current item with a bounded number of native key presses.
		var key := "Up" if popup.get_focused_item() > target else "Down"
		if not _native("key", [key]):
			return false
		await _frames()
	return _fail("could not focus popup item " + text)

func _plot() -> Control:
	for child in lab.panel_body.get_children():
		if child.get_script() == PLOT:
			return child
	return null

func _action(op: Dictionary) -> bool:
	match op.op:
		"ref":
			return await _option(lab.exp_select, op.value)
		"seed":
			return await _option(lab.seed_select, str(int(op.value)))
		"left":
			return await _option(lab.arm_select, op.value)
		"right":
			return await _option(lab.other_select, op.value)
		"pair":
			return lab.right.visible or await _click(lab.pair_button)
		"tab":
			for button in lab.panel_tabs:
				if button.text == "График":
					return await _click(button)
			return _fail("График tab missing")
		"week":
			var plot := _plot()
			var index := int(op.value) - 1
			if plot == null or not plot.is_visible_in_tree() or index >= plot.ticks.size() or int(plot.ticks[index]) != index + 1:
				return _fail("expected week absent from the live Graph")
			var point := Vector2(plot._x(index), plot._bounds().get_center().y)
			return await _click_at(plot.get_global_transform_with_canvas() * point)
		"listed_week":
			var prefix := "%02d · " % int(op.value)
			var panel := _rect(lab.panel_scroll)
			var scrollbar := _rect(lab.panel_scroll.get_v_scroll_bar())
			for child in lab.panel_body.get_children():
				if not child is Button or not child.text.begins_with(prefix):
					continue
				for _attempt in range(12):
					if panel.has_point(_rect(child).get_center()):
						return await _click(child)
					if not await _click_at(Vector2(scrollbar.get_center().x, scrollbar.end.y - 2)):
						return false
				return _fail("REF list could not scroll to week " + str(op.value))
			return _fail("week is missing from the REF list")
		"difference":
			return await _click(lab.divergence)
		"play":
			return await _click(lab.play_button)
		"phase":
			return await _click(lab.phase_button)
		"camera":
			for child in lab.toolbar.get_children():
				if child is Button and child.text == "Камера":
					return await _click(child)
			return _fail("Камера button missing")
		"orbit":
			var point := _screen(_rect(lab.views[0]).get_center())
			if not _native("drag_begin", [int(point.x), int(point.y)]):
				return false
			await _frames()
			if not _native("drag_end", [int(point.x) + 32, int(point.y) - 24]):
				return false
			await _frames()
			return true
	return _fail("unrecognized action " + str(op.op))

func _vec(point: Vector3) -> Array:
	return [point.x, point.y, point.z]

func _snapshot() -> Dictionary:
	var rooms := []
	var layout_ok := true
	var used: Array[Rect2] = []
	var window := Rect2(Vector2.ZERO, Vector2(lab.root.size))
	for control in [lab.views[0], lab.views[1], lab.replies[0], lab.replies[1], lab.sidebar, lab.head]:
		var bounds := _rect(control)
		layout_ok = layout_ok and control.is_visible_in_tree() and window.grow(1).encloses(bounds) and bounds.has_area()
		for previous in used:
			layout_ok = layout_ok and not previous.intersects(bounds)
		used.append(bounds)
	for view in lab.views:
		var room = view.room
		var actor: Node3D = room.people[room.names.find("Роман")].root
		var pos := actor.global_position
		var camera: Camera3D = view.viewport.get_camera_3d()
		var frame: Dictionary = room.frames[room.branch][room.step_index()]
		var camera_state := []
		if camera != null:
			var transform := camera.global_transform
			camera_state = [_vec(transform.origin), _vec(transform.basis.x), _vec(transform.basis.y),
				_vec(transform.basis.z), camera.size, camera.projection, camera.keep_aspect]
		rooms.append({
			"seed": room.case_seed, "arm": room.branch, "week": room.step_index() + 1,
			"frame": room.step_index() * 2 + int(room.seconds - room.step_index() * room.TIMING.BEAT >= room.TIMING.POSE_BLEND),
			"line": frame.get("line"), "action": frame.get("action"), "speaker": frame.get("speaker"),
			"pose": [pos.x, pos.z, rad_to_deg(actor.global_rotation.y)],
			"seconds": room.seconds, "ring_at_roman": room.ring.visible and room.ring.global_position.distance_to(pos) < 0.001,
			"visible": view.is_visible_in_tree() and actor.is_visible_in_tree() and view.viewport.size.x > 1 and view.viewport.size.y > 1,
			"legacy_hud": room.hud.is_visible_in_tree() or room.is_processing_unhandled_input(),
			"active_camera": camera == room.camera_main and not room.camera_together.current,
			"camera": camera_state,
			"labels": view.label_layout(),
		})
	var plot := _plot()
	var row := ""
	var row_unclipped := false
	for child in lab.panel_body.get_children():
		if child is Button and child.button_pressed and child.text.begins_with("%02d · " % (lab.step + 1)):
			row = child.text
			row_unclipped = _rect(lab.panel_scroll).grow(1).encloses(_rect(child))
			break
	var controls := [lab.exp_select, lab.seed_select, lab.arm_select, lab.other_select, lab.pair_button, lab.divergence, lab.sidebar_button]
	var toolbar_y := _rect(lab.exp_select).get_center().y
	for control in controls:
		layout_ok = layout_ok and control.is_visible_in_tree() and window.grow(1).encloses(_rect(control)) \
			and absf(_rect(control).get_center().y - toolbar_y) <= 4
	var plot_unclipped := is_instance_valid(plot) and _rect(lab.panel_scroll).grow(1).encloses(_rect(plot))
	var ref_caption := ""
	for node_name in ["GraphTitle", "RefGraphContext"]:
		var label: Node = lab.panel_body.get_node_or_null(node_name)
		if label is Label and _rect(lab.panel_scroll).grow(1).encloses(_rect(label)):
			ref_caption += label.text + "\n"
	return {
		"source": lab.exp.get("origin"), "experiment": lab.exp.get("id"), "seed": lab.seed,
		"week": lab.step + 1, "playing": lab.playing, "together": lab.together,
		"size": [lab.root.size.x, lab.root.size.y], "layout_ok": layout_ok,
		"criterion": lab.criterion.text, "graph_visible": plot != null and plot.is_visible_in_tree(), "plot_unclipped": plot_unclipped,
		"marker_week": plot.selected + 1 if plot != null else null, "row": row, "row_unclipped": row_unclipped,
		"ref_caption": ref_caption,
		"banner": lab.banner.text, "status": lab.status.text, "ticker": lab.step_label.text, "phase": lab.phase_button.text,
		"prompt": lab.event_line.text, "reply": [lab.replies[0].text, lab.replies[1].text],
		"rooms": rooms,
	}

func _run() -> void:
	if lab.get_script() == null or lab.get_script().resource_path != MAIN:
		_fail("the actual lab_main was not loaded")
		return
	spec = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("PF150_PLAN")))
	await _frames(5)
	if not is_instance_valid(lab.exp_select):
		_fail("the main SceneTree did not build its UI")
		return
	if not _native("focus", [DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE, lab.root.get_window_id())]):
		return
	print("PF150_ROUTE " + JSON.stringify({"script": lab.get_script().resource_path, "driver": DisplayServer.get_name()}))
	for op in spec.actions:
		if not await _action(op):
			return
		if not op.has("id"):
			continue
		print("PF150_STEP " + JSON.stringify({"id": op.id, "observed": _snapshot()}))
		if op.has("png") and spec.capture != "":
			await RenderingServer.frame_post_draw
			var target: String = spec.capture.path_join(op.png + ".png")
			var image := lab.root.get_texture().get_image()
			if image == null or image.is_empty() or image.save_png(target) != OK:
				_fail("could not save rendered frame " + target)
				return
	print("PF150_DONE")
	lab.quit()
'''

# Isolated X11-only helper; no dependency on xdotool and no display fallback.
XINPUT = r'''import ctypes as c
import os
import sys

if not os.environ.get("PF150_PRIVATE_X11") or not os.environ.get("XAUTHORITY"):
    raise SystemExit("refusing input injection without the private Xvfb launch")

def fn(lib, name, returns, *args):
    func = getattr(lib, name)
    func.restype, func.argtypes = returns, args
    return func

x, t = c.CDLL("libX11.so.6"), c.CDLL("libXtst.so.6")
P, I, U, L, S = c.c_void_p, c.c_int, c.c_uint, c.c_ulong, c.c_char_p
d = fn(x, "XOpenDisplay", P, S)(None)
if not d:
    raise SystemExit("could not open private X11 display")
motion = fn(t, "XTestFakeMotionEvent", I, P, I, I, I, L)
button = fn(t, "XTestFakeButtonEvent", I, P, U, I, L)
key = fn(t, "XTestFakeKeyEvent", I, P, U, I, L)
op, *args = sys.argv[1:]
if op == "focus":
    fn(x, "XSetInputFocus", I, P, L, I, L)(d, int(args[0]), 1, 0)
elif op == "key":
    symbol = fn(x, "XStringToKeysym", L, S)(args[0].encode("ascii"))
    code = fn(x, "XKeysymToKeycode", c.c_ubyte, P, L)(d, symbol)
    if not code or not key(d, code, 1, 0) or not key(d, code, 0, 0):
        raise SystemExit("could not inject native key " + args[0])
elif op in ("click", "drag_begin", "drag_end"):
    if not motion(d, -1, *map(int, args), 0):
        raise SystemExit("could not move the native pointer")
    index = 1 if op == "click" else 3
    pressed = (1, 0) if op == "click" else (int(op == "drag_begin"),)
    for state in pressed:
        if not button(d, index, state, 0):
            raise SystemExit("could not inject native button")
else:
    raise SystemExit("unknown input action " + op)
fn(x, "XSync", I, P, I)(d, 0)
fn(x, "XCloseDisplay", I, P)(d)
'''

WRAPPER = r'''#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

engine, original, scratch, *args = json.loads(os.environ["PF150_ENGINE"]) + sys.argv[1:]
if args.count("--path") != 1 or args.count("--script") != 1 or "--headless" in args:
    raise SystemExit("PF150: unexpected graphical case invocation: " + repr(args))
position = args.index("--path") + 1
if Path(args[position]).resolve() != Path(original) or args[args.index("--script") + 1] != "res://pf4_lab/lab_main.gd":
    raise SystemExit("PF150: launcher is not connected to PsyForgeWhite/lab_main")
if "--" not in args or not any(a.startswith("--lab-data=") for a in args[args.index("--") + 1:]):
    raise SystemExit("PF150: no case data passed by primary launcher")
args[position] = scratch
os.execv(engine, [engine, "--display-driver", "x11", "--audio-driver", "Dummy",
                 "--position", "16,16", "--max-fps", "60", *args])
'''


def strip_line(line: str, week: int) -> str:
    match = WEEK_LINE.match(line)
    if match is None:
        return line
    require(int(match[1]) == week, f"reply prefix has wrong week: {line!r}")
    return line[match.end():]


def target(scene: dict, arm: str, week: int) -> dict:
    branches = scene["branches"]
    frame = 2 * (week - 1) + 1
    src = branches[arm][frame]
    event = branches[arm][frame - 1]
    roman = scene["roles"].index("Роман")
    require(src["week"] == week and src["speaker"] == "Роман", f"invalid response frame {arm}/{frame}")
    return {"seed": scene["seed"], "arm": arm, "week": week, "frame": frame,
            "text": strip_line(src["line"], week), "action": src["action"],
            "pose": src["poses"][roman][:3], "situation_pose": event["poses"][roman][:3],
            "prompt": strip_line(event["line"], week)}


def first_difference(scene: dict) -> int:
    branches = scene["branches"]
    require(len(branches["A"]) == len(branches["B"]) and len(branches["A"]) % 2 == 0,
            "invalid paired REF frame counts")
    for frame in range(1, len(branches["A"]), 2):
        if branches["A"][frame]["action"] != branches["B"][frame]["action"]:
            return (frame + 1) // 2
    return 0


def archive_plan(run: Path) -> tuple[list[dict], dict, dict]:
    index = read_object(run / "index.json")
    require(index.get("schema") == "pf4-index-v1", "unexpected archived index schema")
    refs = [exp for exp in index["experiments"] if exp.get("origin") == "reference" and SEED in exp["seeds"]]
    require(len(refs) == 1, "index must uniquely identify the 200000 REF experiment")
    ref = refs[0]
    summary = (run / "reference/summary.json").resolve()
    require(summary.is_relative_to(run), "REF summary leaves archive")
    sample_n = read_object(summary).get("eval_n") if summary.is_file() else None
    sample_n = sample_n if type(sample_n) is int and sample_n > 0 else None
    scenes, sources = {}, {}
    for entry in ref["scenes"]:
        seed, rel = entry["seed"], Path(entry["scene_ref"])
        source = (run / rel).resolve()
        require(not rel.is_absolute() and ".." not in rel.parts and source.is_relative_to(run),
                f"REF scene leaves archive: {rel}")
        require(seed in ref["seeds"] and seed not in scenes, f"invalid archived scene seed {seed}")
        scene = read_object(source)
        require(scene["seed"] == seed, f"{source}: recording seed differs from the index")
        scenes[seed], sources[str(seed)] = scene, {
            "path": str(rel), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    require(SEED in scenes, "no actual scene for REF seed 200000")
    a13, b13 = target(scenes[SEED], "A", 13), target(scenes[SEED], "B", 13)
    a14, b14 = target(scenes[SEED], "A", 14), target(scenes[SEED], "B", 14)
    require((a13["text"], a13["pose"]) == (PLAN, [-0.5, -0.43, -82])
            and (b13["text"], b13["pose"]) == (LISTEN, [-0.15, 0.85, -67]),
            "archive disagrees with the PF45 week 13 acceptance contract")
    require(all(a14[k] == b14[k] for k in ("text", "pose", "action")) and first_difference(scenes[SEED]) == 1,
            "archive disagrees with the PF45 week 14/first difference acceptance contract")

    def content(scene: dict) -> tuple:
        return tuple(target(scene, side, week)[key]
                     for week in (13, 14) for side in ("A", "B") for key in ("text", "action"))

    second = next((seed for seed in ref["seeds"] if seed != SEED and seed in scenes
                   and first_difference(scenes[seed]) and content(scenes[seed]) != content(scenes[SEED])), None)
    require(second is not None, "index lacks a second distinct, comparable REF recording")
    actions = [{"op": "ref", "value": ref["id"]}, {"op": "seed", "value": SEED},
               {"op": "pair"}, {"op": "left", "value": "A"}, {"op": "right", "value": "B"}, {"op": "tab"}]
    expected = {}

    def add(id_: str, op: str, seed: int, week: int, left: str, *, value: Any = None,
            png: bool = False, playing: bool = False, situation: bool = False,
            camera_changes: bool = False) -> None:
        row = {"id": id_, "op": op}
        if value is not None:
            row["value"] = value
        if png:
            row["png"] = id_
        actions.append(row)
        expected[id_] = {"seed": seed, "week": week, "playing": playing, "situation": situation,
                         "camera_changes": camera_changes, "sample_n": sample_n,
                         "rooms": [target(scenes[seed], side, week) for side in (left, "A" if left == "B" else "B")]}

    for prefix, seed in (("primary", SEED), ("second", second)):
        if seed != SEED:
            actions.append({"op": "seed", "value": seed})
        add(prefix + "-week13-a", "week", seed, 13, "A", value=13, png=seed == SEED)
        add(prefix + "-week13-b", "left", seed, 13, "B", value="B", png=seed == SEED)
        if seed == SEED:
            add("situation-b", "phase", seed, 13, "B", situation=True)
            add("situation-a", "left", seed, 13, "A", value="A", situation=True)
            add("situation-restored-response", "phase", seed, 13, "A")
            add("response-b", "left", seed, 13, "B", value="B")
            add("play-synchronized", "play", seed, 13, "B", playing=True)
        add(prefix + "-week14-b", "week", seed, 14, "B", value=14, png=seed == SEED)
        add(prefix + "-week14-a", "left", seed, 14, "A", value="A", png=seed == SEED)
        add(prefix + "-first-difference", "difference", seed, first_difference(scenes[seed]), "A")
        if seed == SEED:
            add("camera-toggle", "camera", seed, 1, "A", camera_changes=True)
            add("camera-orbit", "orbit", seed, 1, "A", camera_changes=True)
    actions.append({"op": "seed", "value": SEED})
    add("primary-restored", "week", SEED, 13, "A", value=13)
    last_week = len(scenes[SEED]["branches"]["A"]) // 2
    add("primary-listed-final", "listed_week", SEED, last_week, "A", value=last_week, png=True)
    return actions, expected, {"experiment": ref["id"], "sources": sources}


def make_probe_project(temp: Path) -> Path:
    probed = temp / "PsyForgeWhite"
    shutil.copytree(PROJECT, probed, ignore=shutil.ignore_patterns(".godot"))
    settings = probed / "project.godot"
    content = settings.read_text(encoding="utf-8")
    key = 'PF150Observer="*res://pf150_observer.gd"\n'
    if re.search(r"(?m)^\[autoload\]\s*$", content):
        content = re.sub(r"(?m)^\[autoload\][ \t]*$", "[autoload]\n" + key, content, count=1)
    else:
        content += "\n[autoload]\n" + key
    settings.write_text(content, encoding="utf-8")
    (probed / "pf150_observer.gd").write_text(OBSERVER, encoding="utf-8")
    return probed


def same_numeric_tree(a: Any, b: Any, tolerance: float = 1e-5) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same_numeric_tree(x, y, tolerance) for x, y in zip(a, b))
    return (type(a) in (float, int) and type(b) in (float, int)
            and math.isclose(a, b, rel_tol=0.0, abs_tol=tolerance))


def pose_matches(actual: list, expected: list) -> bool:
    if not isinstance(actual, list) or not isinstance(expected, list) or len(actual) != 3 or len(expected) != 3:
        return False
    if not all(type(v) in (float, int) and math.isfinite(v) for v in actual + expected):
        return False
    return (math.hypot(actual[0] - expected[0], actual[1] - expected[1]) <= POS_TOL + 1e-12
            and abs((actual[2] - expected[2] + 180) % 360 - 180) <= YAW_TOL + 1e-12)


def line_matches(actual: Any, expected: str, week: int) -> bool:
    try:
        return isinstance(actual, str) and strip_line(actual, week) == expected
    except SmokeFailure:
        return False


def compare_steps(expected: dict, observed: dict, experiment: str, size: list[int]) -> list[dict]:
    report, previous = [], None
    for key, want in expected.items():
        got = observed.get(key)
        errors: list[str] = []

        def check(accepted: Any, label: str) -> None:
            if not accepted:
                errors.append(label)

        if got is None:
            report.append({"id": key, "expected": want, "observed": None, "errors": ["checkpoint not reached"]})
            previous = None
            continue
        for field in ("seed", "week", "playing"):
            check(got[field] == want[field], f"{field} mismatch")
        check(got["source"] == "reference" and got["experiment"] == experiment
              and f"seed {want['seed']}" in got["banner"], "wrong REF source, experiment or seed banner")
        check(got["size"] == size and got["layout_ok"] and got["graph_visible"] and got["together"],
              "window resolution, room, replies, graph or HUD geometry")
        check(got["plot_unclipped"], "the REF plot is outside the visible panel")
        if want["sample_n"] is not None:
            check(f"{want['sample_n']} сценариев" in got["ref_caption"], "visible REF caption does not identify the archive sample size")
        week = want["week"]
        frame = 2 * (week - 1) + 1
        check(line_matches(got["prompt"], want["rooms"][0]["prompt"], week),
              "visible situation is from the wrong archive event")
        situation = got["phase"] == "Ситуация" if want["playing"] else want["situation"]
        actual_frame = frame - int(situation)
        check(got["phase"] == ("Ситуация" if situation else "Ответ"), "phase control does not match the scene")
        check(got["marker_week"] == week and got["ticker"].startswith(f"{week:02d} /")
              and got["status"].startswith(f"Кадр {actual_frame} / {frame - 1}–{frame}"),
              "graph marker/HUD frame not synchronized")
        check(got["criterion"] == "Действие", "not using action divergence")
        row = got["row"].removeprefix(f"{week:02d} · ").split(" / ")
        check(got["row_unclipped"], "the selected graph row is outside the visible panel")
        same_action = want["rooms"][0]["action"] == want["rooms"][1]["action"]
        check(len(row) == 2 and (row[0] == row[1]) == same_action, "selected graph row misstates equality")
        rooms = got["rooms"]
        check(len(rooms) == 2, "expected two live rooms")
        if len(rooms) == 2:
            check(same_numeric_tree(rooms[0]["seconds"], rooms[1]["seconds"]), "room clocks not synchronized")
            check(bool(rooms[0]["camera"]) and same_numeric_tree(rooms[0]["camera"], rooms[1]["camera"]),
                  "camera projections/transforms do not match")
            if previous is not None:
                same_camera = same_numeric_tree(rooms[0]["camera"], previous["rooms"][0]["camera"])
                check(same_camera != want["camera_changes"], "camera failed to change or drifted unexpectedly")
        for i, (desired, actual) in enumerate(zip(want["rooms"], rooms)):
            for field in ("seed", "arm", "week", "action"):
                check(actual[field] == desired[field], f"room {i} {field} mismatch")
            check(actual["speaker"] == "Роман" and line_matches(actual["line"], desired["text"], week),
                  f"room {i} loaded the wrong response")
            check(actual["frame"] == actual_frame, f"room {i} not at absolute phase frame")
            if situation:
                check(got["reply"][i] == f"{desired['arm']}  /  Ситуация" and not actual["ring_at_roman"],
                      f"room {i} reply or speaker leaked into the situation")
                if not want["playing"]:
                    check(pose_matches(actual["pose"], desired["situation_pose"]),
                          f"room {i} paused situation pose outside tolerance")
            else:
                reply = got["reply"][i].split("\n", 1)
                check(len(reply) == 2 and reply[0].startswith(f"{desired['arm']}  /  Роман")
                      and line_matches(reply[1], desired["text"], week), f"room {i} visible reply text mismatch")
                check(pose_matches(actual["pose"], desired["pose"]), f"room {i} Roman world x/z/yaw outside tolerance")
                check(actual["ring_at_roman"], f"room {i} active speaker marker not on Roman")
            check(actual["visible"] and not actual["legacy_hud"] and actual["active_camera"],
                  f"room {i} hidden, intercepted by legacy HUD, or not using its main camera")
            check(actual["labels"]["overlapping_pairs"] == 0 and actual["labels"]["outside_viewport"] == 0,
                  f"room {i} overlapping or out-of-viewport figure labels")
        report.append({"id": key, "expected": want, "observed": got, "errors": errors})
        previous = got if len(rooms) == 2 else None
    return report


def parse_trace(stdout: str, returncode: int, expected: dict) -> tuple[dict, list[str]]:
    trace, routes, done, errors = {}, [], 0, []
    for line in stdout.splitlines():
        if line.startswith("PF150_STEP "):
            try:
                item = json.loads(line.removeprefix("PF150_STEP "))
                if item["id"] in trace:
                    errors.append("duplicate checkpoint " + item["id"])
                trace[item["id"]] = item["observed"]
            except (ValueError, KeyError, TypeError):
                errors.append("invalid checkpoint data")
        elif line.startswith("PF150_ROUTE "):
            try:
                routes.append(json.loads(line.removeprefix("PF150_ROUTE ")))
            except ValueError:
                errors.append("invalid native launch data")
        elif line.startswith("PF150_BLOCKED "):
            errors.append(line.removeprefix("PF150_BLOCKED "))
        elif line == "PF150_DONE":
            done += 1
    if (returncode != 0 or ERROR_LINE.search(stdout) or done != 1
            or routes != [{"script": MAIN, "driver": "X11"}]):
        errors.append("primary graphical Godot route failed or its unique completion is missing")
    if list(trace) != list(expected):
        errors.append("incomplete or out-of-order native input checkpoints")
    return trace, errors


def write_evidence(path: Path, content: bytes) -> None:
    # Replace the evidence entry itself; never follow an existing destination
    # symlink or change an older PDF/PNG/JSON through a hard link.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        staged = Path(file.name)
        try:
            file.write(content)
            file.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def launch(run: Path, temp: Path, args: argparse.Namespace) -> bool:
    # Run source is never used as writable launch data and all observer writes
    # are either scratch or the explicitly requested PF150 evidence directory.
    actions, expected, provenance = archive_plan(run)
    godot = find_godot()
    case = copy_run(run, temp)
    project = make_probe_project(temp)
    provenance["lab_main_sha256"] = hashlib.sha256((project / MAIN[6:]).read_bytes()).hexdigest()
    wrapper = temp / "godot-observed"
    wrapper.write_text(WRAPPER, encoding="utf-8")
    wrapper.chmod(0o700)
    xinput = temp / "input.py"
    xinput.write_text(XINPUT, encoding="utf-8")
    plan = temp / "plan.json"
    env = {
        "GODOT_BIN": str(wrapper),
        "PF150_ENGINE": json.dumps([godot, str(PROJECT), str(project)]),
        "PF150_PRIVATE_X11": "true",
        "PF150_PYTHON": sys.executable,
        "PF150_XINPUT": str(xinput),
        "PF150_PLAN": str(plan),
    }
    all_ok = True
    for resolution in args.resolution or ("1152x720", "1920x1080"):
        evidence = args.out / resolution if args.out else None
        capture = temp / ("capture-" + resolution) if evidence else None
        if capture:
            capture.mkdir()
            require(evidence.resolve() == evidence, f"evidence directory is redirected: {evidence}")
            evidence.mkdir(parents=True, exist_ok=True)
        plan.write_text(json.dumps({"actions": actions, "capture": str(capture or "")},
                                   ensure_ascii=False), encoding="utf-8")
        argv = ["xvfb-run", "-a", "-s", "-screen 0 2200x1300x24 -nolisten tcp",
                "env", *(f"{k}={v}" for k, v in env.items()),
                "./start-psyforge.sh", "case", "--run", str(case), "--resolution", resolution]
        command = shlex.join([
            "./start-psyforge.sh", "case", "--run", str(run.relative_to(ROOT) if run.is_relative_to(ROOT) else run),
            "--resolution", resolution,
        ])
        try:
            proc = run_command(argv, temp, args.timeout)
            stdout = proc.stdout
            trace, errors = parse_trace(stdout, proc.returncode, expected)
        except TimeoutExpired as exc:
            stdout = exc.output or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", "replace")
            trace, errors = parse_trace(stdout, -1, expected)
            errors.append(f"native case timed out after {args.timeout:g}s")
        size = [int(x) for x in resolution.split("x")]
        steps = compare_steps(expected, trace, provenance["experiment"], size)
        rendered = {}
        if capture:
            for action in (row for row in actions if "png" in row):
                name = action["png"] + ".png"
                path = capture / name
                content = path.read_bytes() if path.is_file() else b""
                if (len(content) < 24 or content[:8] != b"\x89PNG\r\n\x1a\n"
                        or list(struct.unpack(">II", content[16:24])) != size):
                    errors.append("missing or wrong-size rendered capture: " + name)
                    continue
                rendered[action["id"]] = {"file": name, "size": size,
                                           "sha256": hashlib.sha256(content).hexdigest()}
                write_evidence(evidence / name, content)
        success = not errors and all(not row["errors"] for row in steps)
        status = "PASS" if success else "FAIL"
        result = {"status": status, "command": command, "input": "native X11/XTest on private Xvfb",
                  "scope": "REF acceptance only; no LOCAL generation or comparison claimed",
                  "bounds": {"horizontal_metres": POS_TOL, "yaw_degrees": YAW_TOL},
                  "provenance": provenance, "errors": errors, "steps": steps, "rendered": rendered}
        if evidence:
            write_evidence(evidence / "godot.log", stdout.encode("utf-8"))
            write_evidence(evidence / "accept.json",
                           (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(f"PF150 REF {resolution}: {status} — {command}", flush=True)
        for row in steps:
            got = row["observed"]
            brief = [] if got is None else [
                (r["seed"], r["frame"], r["arm"], text.split("\n")[-1], [round(n, 4) for n in r["pose"]])
                for r, text in zip(got["rooms"], got["reply"])
            ]
            print(f"  {row['id']}: {brief}" + (f" — {'; '.join(row['errors'])}" if row["errors"] else ""))
        for error in errors:
            print(f"  FAIL: {error}", file=sys.stderr)
        if not success and not evidence:
            print(stdout, file=sys.stderr, end="")
        all_ok = all_ok and success
    return all_ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=ARCHIVE, help="existing RUN, opened read-only")
    parser.add_argument("--out", type=Path, help="optional evidence directory within runs/pf150-current")
    parser.add_argument("--resolution", action="append", choices=("850x620", "1152x720", "1920x1080"),
                        help="repeat to specify sizes (default: 1152x720 and 1920x1080)")
    parser.add_argument("--timeout", type=float, default=120.0, help="per-size native launch timeout")
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be positive and finite")
    try:
        require(shutil.which("xvfb-run"), "xvfb-run unavailable: native input acceptance is unverified")
        run = args.run.resolve(strict=True)
        if args.out:
            args.out = args.out.resolve()
            require(args.out.is_relative_to(OUT.resolve()) and not args.out.is_relative_to(run)
                    and not run.is_relative_to(args.out), "evidence must be within PF150 OUT, apart from the source RUN")
        with tempfile.TemporaryDirectory(prefix="pf150-accept-") as directory:
            return 0 if launch(run, Path(directory), args) else 1
    except (SmokeFailure, OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(f"PF150 REF FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
