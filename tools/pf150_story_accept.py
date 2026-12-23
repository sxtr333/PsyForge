#!/usr/bin/env python3
"""Verify Roman's fork and restart with real case input on private Xvfb."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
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

from psyforge.pf4.pf150_story import build_story_record, explain_fork, fork_story
from tools import pf150_accept as native

OUT = native.OUT / "story-accept"

PROBE = r'''extends "res://pf150_observer.gd"

func _button_in(parent: Node, field: String, value: String) -> BaseButton:
	for node in parent.get_children():
		if node is BaseButton and node.is_visible_in_tree() and str(node.get(field)) == value:
			return node
		var child := _button_in(node, field, value)
		if child != null:
			return child
	return null

func _clip_click(control: Control, scroll: bool) -> bool:
	if not is_instance_valid(control) or (control is BaseButton and control.disabled):
		return _fail("native control omitted, hidden or disabled")
	if scroll and not await _scroll_to(control):
		return false
	return await _click(control)

func _scroll_to(control: Control, fully := false) -> bool:
	var panel := _rect(lab.panel_scroll)
	for i in range(65):
		var bounds := _rect(control)
		if panel.grow(1).encloses(bounds) if fully else panel.has_point(bounds.get_center()):
			return true
		if i == 64:
			break
		var at := _screen(panel.get_center())
		var direction := 1 if bounds.end.y > panel.end.y else -1
		var before: int = lab.panel_scroll.scroll_vertical
		if not _native("wheel", [roundi(at.x), roundi(at.y), direction]):
			return false
		await _frames(3)
		if before == lab.panel_scroll.scroll_vertical:
			break
	return _fail("native wheel could not reach %s: control=%s panel=%s offset=%d limit=%.0f" % [
		control.name, _rect(control), panel, lab.panel_scroll.scroll_vertical,
		lab.panel_scroll.get_v_scroll_bar().max_value - lab.panel_scroll.get_v_scroll_bar().page])

func _open_saved(id: String) -> bool:
	var control := _button_in(lab.panel_body, "name", "StorySavedForks") as OptionButton
	if control == null:
		return _fail("StorySavedForks is missing after fresh case launch")
	var target := -1
	for i in range(control.item_count):
		if str(control.get_item_metadata(i)) == id:
			target = i
			break
	if target < 0:
		return _fail("saved fork ID is missing from the actual options")
	if not await _clip_click(control, true):
		return false
	var popup := control.get_popup()
	if not popup.visible:
		return _fail("native input did not open StorySavedForks")
	for i in range(control.item_count + 1):
		if popup.get_focused_item() == target:
			print("PF150_SAVED_INPUT " + JSON.stringify({
				"selected_before": control.selected, "target": target,
				"allow_reselect": control.allow_reselect, "method": "native Return",
			}))
			if not _native("key", ["Return"]):
				return false
			await _frames()
			# The panel and popup may be freed by the real selection.
			print("PF150_SAVED_RESULT " + JSON.stringify({
				"experiment": lab.exp.get("id"), "popup_open": popup.visible if is_instance_valid(popup) else false,
			}))
			return true
		if not _native("key", ["Up" if popup.get_focused_item() > target else "Down"]):
			return false
		await _frames()
	return _fail("native input could not select the saved fork")

func _show_consequences() -> bool:
	var left := lab.panel_body.find_child("StoryConsequenceLeft", true, false) as Label
	var right := lab.panel_body.find_child("StoryConsequenceRight", true, false) as Label
	if left == null or right == null:
		return _fail("side-labelled consequence cards are missing")
	var pane := _rect(lab.panel_scroll)
	var point := _screen(pane.get_center())
	for i in range(12):
		var bounds := _rect(left).merge(_rect(right))
		if pane.grow(1).encloses(bounds):
			return true
		var direction := -1 if bounds.position.y < pane.position.y else 1
		var before: int = lab.panel_scroll.scroll_vertical
		if not _native("wheel", [roundi(point.x), roundi(point.y), direction]):
			return false
		await _frames(3)
		if before == lab.panel_scroll.scroll_vertical:
			break
	return _fail("native scrolling could not display both consequence cards")

func _filter_partner(value: String) -> bool:
	var control := _button_in(lab.panel_body, "name", "StoryPartnerFilter") as OptionButton
	if control == null:
		return _fail("story timeline filter is missing")
	var target := -1
	for i in range(control.item_count):
		if control.get_item_text(i) == value:
			target = i
			break
	if target < 0:
		return _fail("no story timeline filter option: " + value)
	if control.selected == target:
		return true
	if not await _clip_click(control, true):
		return false
	var popup := control.get_popup()
	if not popup.visible:
		return _fail("timeline filter did not open")
	for i in range(control.item_count + 1):
		if popup.get_focused_item() == target:
			if not _native("key", ["Return"]):
				return false
			await _frames(3)
			var refreshed := _button_in(lab.panel_body, "name", "StoryPartnerFilter") as OptionButton
			return (refreshed != null and refreshed.get_item_text(refreshed.selected) == value) or _fail("timeline filter did not retain selection")
		if not _native("key", ["Up" if popup.get_focused_item() > target else "Down"]):
			return false
		await _frames()
	return _fail("could not focus timeline filter option")

func _story_action(op: Dictionary) -> bool:
	match op.op:
		"observe": return true
		"show_consequences": return await _show_consequences()
		"show_story_summary":
			var summary := lab.panel_body.find_child("StoryDivergenceSummary", true, false) as Label
			return await _scroll_to(summary, true) if summary != null else _fail("story divergence summary missing")
		"filter": return await _filter_partner(op.value)
		"search":
			var field := lab.panel_body.find_child("StorySearchField", true, false) as LineEdit
			if not await _clip_click(field, true):
				return false
			if not _native("ctrl_key", ["a"]):
				return false
			await _frames()
			var query := str(op.value)
			if query.is_empty():
				if not _native("key", ["BackSpace"]):
					return false
			else:
				DisplayServer.clipboard_set(query)
				if not _native("ctrl_key", ["v"]):
					return false
			await _frames()
			return field.text == query or _fail("native search entry did not keep the text")
		"search_keys":
			for key in op.value:
				if not _native("key", [str(key)]):
					return false
				await _frames()
			return true
		"entry": return await _clip_click(_button_in(lab.root, "name", "RomanLife"), false)
		"choose": return await _clip_click(_button_in(lab.panel_body, "name", str(op.value)), true)
		"choose_visible":
			var control := _button_in(lab.panel_body, "name", str(op.value))
			if control == null or not _rect(lab.panel_scroll).grow(1).encloses(_rect(control)):
				return _fail("%s is not fully visible without scrolling" % op.value)
			return await _clip_click(control, false)
		"panel": return await _clip_click(_button_in(lab.panel_body, "text", str(op.value)), true)
		"step": return await _clip_click(_button_in(lab.footer, "text", str(op.value)), false)
		"tab":
			for button in lab.panel_tabs:
				if button.text == op.value:
					return await _clip_click(button, false)
		"arm": return await _option(lab.arm_select, op.value)
		"open_saved": return await _open_saved(op.value)
		"phase": return await _clip_click(lab.phase_button, false)
		"play": return await _clip_click(lab.play_button, false)
		"speed": return await _clip_click(lab.speed_button, false)
		"source": return await _option(lab.exp_select, op.value)
		"hold":
			var until := Time.get_ticks_msec() + roundi(float(op.value) * 1000)
			while Time.get_ticks_msec() < until:
				await _frames(1)
			return true
		"wait_progress":
			var deadline := Time.get_ticks_msec() + 4000
			while lab.playing and lab.elapsed < float(op.value) and Time.get_ticks_msec() < deadline:
				await _frames(1)
			return (lab.playing and lab.elapsed >= float(op.value)) or _fail("playback did not progress")
		"wait_reply":
			var deadline := Time.get_ticks_msec() + 4000
			while lab.playing and lab.painted_event and Time.get_ticks_msec() < deadline:
				await _frames(1)
			# The phase signal changes the controls immediately, then Godot
			# lays out the new cards on the subsequent render.
			await _frames(2)
			return (lab.playing and not lab.painted_event) or _fail("playback did not enter the reply phase")
		"wait_end":
			if lab.step + 1 != int(op.value):
				return _fail("started playback on %d instead of %d" % [lab.step + 1, int(op.value)])
			var deadline := Time.get_ticks_msec() + 7000
			while lab.playing and Time.get_ticks_msec() < deadline:
				await _frames(1)
			return not lab.playing or _fail("playback did not stop at the end")
		"camera_link": return await _clip_click(lab.camera_lock, false)
		"orbit": return await _action({"op": "orbit"})
		"camera_preset": return await _action({"op": "camera"})
		"pair_toggle": return await _clip_click(lab.pair_button, false)
		"actor":
			return await _click(lab.views[int(op.value[0])].labels[int(op.value[1])])
		"map_edge":
			var graph: Control = lab.map_graph
			var clip := _rect(lab.panel_scroll)
			for i in range(graph.edges.size()):
				if graph.edges[i].slice(0, 2) != op.value.edge:
					continue
				var line: PackedVector2Array = graph.call("_line", i)
				for t in [0.5, 0.25, 0.75]:
					var point := graph.get_global_transform_with_canvas() * line[0].lerp(line[1], t)
					if clip.has_point(point):
						return await _click_at(point)
			return await _clip_click(_button_in(lab.panel_body, "text", str(op.value.button)), true)
		"camera_orbit":
			var point := _screen(_rect(lab.views[int(op.value)]).get_center())
			if not _native("drag_begin", [int(point.x), int(point.y)]):
				return false
			await _frames()
			if not _native("drag_end", [int(point.x) + 32, int(point.y) - 24]):
				return false
			await _frames()
			return true
		"camera_zoom":
			var point := _screen(_rect(lab.views[int(op.value)]).get_center())
			if not _native("wheel", [roundi(point.x), roundi(point.y), -1]):
				return false
			await _frames()
			return true
		"scroll":
			var point := _screen(_rect(lab.panel_scroll).get_center())
			for i in range(absi(int(op.value))):
				if not _native("wheel", [roundi(point.x), roundi(point.y), signi(int(op.value))]):
					return false
				await _frames(3)
			return true
	return _fail("story GUI control missing for " + str(op))

func _labels_of(parent: Node, unclipped := false) -> Array:
	var rows := []
	for node in parent.get_children():
		if node is Label and node.is_visible_in_tree():
			if not unclipped or _rect(lab.panel_scroll).grow(1).encloses(_rect(node)):
				rows.append(node.text)
		rows.append_array(_labels_of(node, unclipped))
	return rows

func _room(view, index: int, side: String) -> Dictionary:
	var room = view.room
	var at: int = room.step_index()
	var frame: Dictionary = room.frames[room.branch][at]
	var event: Dictionary = lab.lookup.get("%s:%d" % [side, lab.step], {})
	var labels := []
	var actors := []
	var props := []
	var sets := []
	for i in range(room.people.size()):
		if room.people[i].root.is_visible_in_tree():
			actors.append(i)
		if view.labels[i].is_visible_in_tree():
			labels.append(view.labels[i].text)
	for prop in room.props:
		if prop.is_visible_in_tree():
			props.append(_vec(prop.global_position))
	for label in room.story_sets:
		if room.story_sets[label].is_visible_in_tree():
			sets.append(label)
	var mother_hand: Node3D = room.people[0].limbs[1][5]
	var camera: Camera3D = view.viewport.get_camera_3d()
	var state := []
	if camera != null:
		var t := camera.global_transform
		state = [_vec(t.origin), _vec(t.basis.x), _vec(t.basis.y), _vec(t.basis.z),
			camera.size, camera.projection, camera.keep_aspect]
	return {
		"arm": room.branch, "week": at + 1, "event": frame.get("event_id"),
		"frame": at * 2 + int(room.seconds - at * room.TIMING.BEAT >= room.TIMING.POSE_BLEND),
		"seconds": room.seconds, "roles": room.scene_roles, "visible_actors": actors, "visible_tags": labels,
		"labels": view.label_layout(), "location": room.scene_kind, "visible_sets": sets,
		"record_id": event.get("record_id"),
		"observation": event.get("observation"), "context": event.get("prompt_visible"),
		"action": frame.get("action"), "line": frame.get("line"), "item": event.get("item"),
		"props": props, "prop_place": room.agreement_place, "table": room.agreement_table.is_visible_in_tree(),
		"partner_hand": _vec(mother_hand.global_position), "camera": state,
		"own_camera": camera == room.camera_main and not room.camera_together.current,
		"visible": view.is_visible_in_tree() and view.viewport.size.x > 1 and view.viewport.size.y > 1,
		"reply": lab.replies[index].text, "reply_visible": lab.reply_cards[index].is_visible_in_tree(),
		"reply_needs_scroll": lab.reply_scrolls[index].get_v_scroll_bar().visible,
		"side_prompt": lab.side_prompts[index].text if lab.side_prompt_scrolls[index].is_visible_in_tree() else null,
		"side_prompt_needs_scroll": lab.side_prompt_scrolls[index].get_v_scroll_bar().visible,
	}

func _state() -> Dictionary:
	var camera_settings := []
	for view in lab.views:
		camera_settings.append([view.room.yaw, view.room.pitch, view.room.zoom])
	var result := {
		"source": lab.exp.get("origin"), "experiment": lab.exp.get("id"), "pid": OS.get_process_id(),
		"size": [lab.root.size.x, lab.root.size.y], "playing": lab.playing,
		"banner": lab.banner.text, "camera_settings": camera_settings,
		"tab": lab.panel_tabs[lab.tab].text, "coverage": lab.local_coverage,
		"toolbar_single_row": lab.toolbar.get_line_count() == 1,
		"tab_pressed": lab.panel_tabs[lab.tab].button_pressed,
		"pair_visible": lab.right.visible, "linked_cameras_visible": lab.camera_lock.visible,
		"playback": {"week": lab.step + 1, "label": lab.play_button.text, "elapsed": lab.elapsed,
			"phase": lab.phase_button.text, "paused_offset": lab.paused_offset, "speed": lab.speed,
			"clocks": [lab.views[0].room.seconds, lab.views[1].room.seconds],
			"replies": [lab.replies[0].text, lab.replies[1].text], "time_ms": Time.get_ticks_msec()},
	}
	if result.source != "story":
		return result
	var window := Rect2(Vector2.ZERO, Vector2(lab.root.size))
	var groups: Array[Control] = [lab.head, lab.sidebar, lab.views[0], lab.reply_cards[0]]
	if lab.together:
		groups.append_array([lab.views[1], lab.reply_cards[1]])
	var rects: Array[Rect2] = []
	var layout_ok := true
	for node in groups:
		var r := _rect(node)
		layout_ok = layout_ok and node.is_visible_in_tree() and r.has_area() and window.grow(1).encloses(r)
		for p in rects:
			layout_ok = layout_ok and not r.intersects(p)
		rects.append(r)
	var eid := "E%03d" % (lab.step + 1)
	var timeline := _button_in(lab.panel_body, "name", "StoryEvent_" + eid)
	var filtered_events := []
	var unclipped_events := []
	var timeline_clip := _rect(lab.panel_scroll).grow(1)
	for button in lab.panel_body.find_children("StoryEvent_*", "Button", true, false):
		var event_id := str(button.name).trim_prefix("StoryEvent_")
		filtered_events.append(event_id)
		if button.is_visible_in_tree() and timeline_clip.encloses(_rect(button)):
			unclipped_events.append([event_id, button.text])
	var source := _button_in(lab.panel_body, "name", "StorySource_E002")
	var saved := _button_in(lab.panel_body, "name", "StorySavedForks") as OptionButton
	var why := _button_in(lab.panel_body, "name", "StoryWhy")
	var search := lab.panel_body.find_child("StorySearchField", true, false) as LineEdit
	var relation: Array = []
	if is_instance_valid(lab.map_graph) and lab.map_graph.selected >= 0:
		relation = lab.map_graph.edges[lab.map_graph.selected].slice(0, 2)
	var options := []
	var option_labels := {}
	if saved != null:
		for i in range(saved.item_count):
			if saved.get_item_metadata(i) is String:
				options.append(saved.get_item_metadata(i))
				option_labels[saved.get_item_metadata(i)] = saved.get_item_text(i)
	result.merge({
		"week": lab.step + 1, "together": lab.together, "camera_linked": not lab.free_camera,
		"layout_ok": layout_ok, "phase": lab.phase_button.text,
		"hud": lab.status.text, "prompt_hud": lab.event_line.text, "error": lab.story_error,
		"prompt_needs_scroll": lab.event_scroll.get_v_scroll_bar().visible,
		"room_heights": [lab.views[0].size.y, lab.views[1].size.y],
		"room_widths": [lab.views[0].size.x, lab.views[1].size.x],
		"timeline_selected": timeline is Button and timeline.button_pressed,
		"timeline_observation": timeline.tooltip_text.get_slice("\n", 1) if timeline != null else null,
		"timeline_events": filtered_events,
		"timeline_unclipped_events": unclipped_events,
		"timeline_search": [search.text, search.has_focus(), search.caret_column] if search != null else null,
		"source_button": [str(source.name), source.text, source.tooltip_text] if source != null else null,
		"why_enabled": why != null and not why.disabled,
		"saved_menu_ids": options, "saved_menu_labels": option_labels, "schedule_hash": lab.exp.get("schedule_hash"),
		"panel": _labels_of(lab.panel_body), "panel_unclipped": _labels_of(lab.panel_body, true),
		"relation": relation,
		"fork": lab.exp.get("fork"),
		"rooms": [_room(lab.views[0], 0, lab.arm)],
	})
	if lab.together:
		result.rooms.append(_room(lab.views[1], 1, lab.other_arm))
	return result

func _run() -> void:
	if lab.get_script() == null or lab.get_script().resource_path != MAIN:
		_fail("the actual lab_main was not loaded")
		return
	spec = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("PF150_PLAN")))
	await _frames(5)
	if not is_instance_valid(lab.exp_select):
		_fail("main case did not build its UI")
		return
	if not _native("focus", [DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE, lab.root.get_window_id())]):
		return
	print("PF150_ROUTE " + JSON.stringify({"script": lab.get_script().resource_path, "driver": DisplayServer.get_name()}))
	for op in spec.actions:
		if not await _story_action(op):
			print("PF150_BLOCKED could not perform " + JSON.stringify(op))
			return
		if not op.has("id"):
			continue
		print("PF150_STEP " + JSON.stringify({"id": op.id, "observed": _state()}))
		if op.get("png") == true:
			await RenderingServer.frame_post_draw
			var file: String = spec.capture.path_join(op.id + ".png")
			var image := lab.root.get_texture().get_image()
			if image == null or image.is_empty() or image.save_png(file) != OK:
				_fail("could not save rendered frame " + file)
				return
	print("PF150_DONE")
	lab.quit()
'''

WHEEL = '''elif op == "wheel":
    px, py, direction = map(int, args)
    if not motion(d, -1, px, py, 0):
        raise SystemExit("could not position the wheel pointer")
    index = 5 if direction > 0 else 4
    for state in (1, 0):
        if not button(d, index, state, 0):
            raise SystemExit("could not inject native wheel")
elif op == "ctrl_key":
    keysym = fn(x, "XStringToKeysym", L, S)
    keycode = fn(x, "XKeysymToKeycode", c.c_ubyte, P, L)
    ctrl = keycode(d, keysym(b"Control_L"))
    letter = keycode(d, keysym(args[0].encode("ascii")))
    if not ctrl or not letter or not all(key(d, code, press, 0)
                                        for code, press in ((ctrl, 1), (letter, 1), (letter, 0), (ctrl, 0))):
        raise SystemExit("could not inject native control chord")
'''


def plan() -> tuple[list[tuple[list[dict], dict]], dict, dict]:
    original = build_story_record("A")
    fork = fork_story("A", 2, "agree")  # oracle only: the app commits it through its real button
    native.require(original["events"][1]["decision"]["action"] == "ask", "canonical A/E002 action changed")
    native.require(fork["changed_steps"][:4] == [2, 3, 4, 5] and original["events"][0] == fork["events"][0],
                   "oracle no longer contains the requested causal path from E002 to E005")
    native.require(original["schedule_hash"] == fork["schedule_hash"] and all(
        a["observation"] == b["observation"] for a, b in zip(original["events"], fork["events"], strict=True)),
        "oracle forks the external world rather than only Roman's choices")
    why = explain_fork(fork, 4)
    runs: list[tuple[list[dict], dict]] = []

    def run_builder():
        actions, expected = [], {}
        runs.append((actions, expected))

        def action(op: str, value: Any = None) -> None:
            actions.append({"op": op, "value": value})

        def checkpoint(id_: str, step: int = 0, *, view: str = "AB", canonical: bool = False,
                       mode: str = "event", png: bool = False, situation: bool = False,
                       linked: bool = True, camera_move: str = "", saved: bool = False,
                       actor: str | None = None, relation: tuple[str, str] | None = None) -> None:
            actions.append({"op": "observe", "id": id_, "png": png})
            state: dict = {"experiment": "STORY" if canonical else fork["id"],
                           "step": step, "mode": mode, "situation": situation, "linked": linked,
                           "camera_move": camera_move, "saved": saved, "view": view, "actor": actor,
                           "relation": relation}
            if step:
                state["schedule_hash"] = original["schedule_hash"]
                state["rooms"] = []
                for side in view:
                    record = original if side == "A" else fork
                    row = record["events"][step - 1]
                    item = row["item"]
                    if situation and any(change["field"].endswith(".item") for change in row["state_changes"]):
                        item = next((past["item"] for past in reversed(record["events"][:step - 1])
                                     if past["topic"] == row["topic"] and past["item"] is not None), None)
                    state["rooms"].append({"arm": side, "record_id": record["id"], "row": row,
                                           "pose_item": {None: "", "shared": "common", "mother": "partner", "roman": "roman"}[
                                               None if item is None else item["zone"]]})
                if mode == "why":
                    state["why"] = why
            expected[id_] = state

        def seek(step: int, tab: str = "Шкала") -> None:
            action("tab", "Шкала")
            action("choose", f"StoryEvent_E{step:03d}")
            if tab != "Шкала":
                action("tab", tab)

        return action, checkpoint, seek

    act, check, seek = run_builder()
    check("boot")
    act("entry")
    check("canonical-e001", 1, canonical=True, view="A")
    act("step", "›")
    check("step-forward-e002", 2, canonical=True, view="A")
    act("phase")
    check("unplaced-item-e002", 2, canonical=True, view="A", situation=True, png=True)
    act("phase")
    act("step", "‹")
    check("step-backward-e001", 1, canonical=True, view="A")
    seek(2)
    check("timeline-e002", 2, canonical=True, view="A", mode="timeline")
    act("tab", "Событие")
    check("canonical-e002", 2, canonical=True, view="A")
    act("choose", "StoryAction_agree")
    check("fork-e002", 2, png=True)
    seek(3)
    check("work-e003", 3, mode="timeline")
    seek(4)
    check("timeline-e004", 4, mode="timeline")
    act("tab", "Событие")
    check("consequences-e004", 4, png=True)
    act("show_consequences")
    check("consequences-detail-e004", 4, mode="event_unclipped", png=True)
    act("phase")
    check("object-before-e004", 4, situation=True, png=True)
    act("tab", "Память")
    check("memory-before-e004", 4, mode="memory", situation=True)
    act("phase")
    check("memory-after-e004", 4, mode="memory")
    act("phase")
    act("tab", "Карта")
    act("arm", "B")
    check("map-before-e004", 4, mode="map", view="BA", situation=True)
    act("phase")
    check("map-after-e004", 4, mode="map", view="BA")
    act("actor", [0, 1])
    act("map_edge", {"edge": ["r", "b"], "button": "Роман  →  Граница"})
    check("relation-picked-e004", 4, mode="map", view="BA", relation=("r", "b"), png=True)
    act("phase")
    check("relation-before-e004", 4, mode="map", view="BA", situation=True, relation=("r", "b"))
    act("phase")
    check("relation-after-e004", 4, mode="map", view="BA", relation=("r", "b"), png=True)
    act("arm", "A")
    check("relation-after-swap-e004", 4, mode="map", relation=("r", "b"), png=True)
    act("step", "‹")
    check("relation-reset-e003", 3, mode="map", relation=("w", "r"))
    act("step", "›")
    check("relation-default-e004", 4, mode="map", relation=("m", "r"))
    act("tab", "Событие")
    check("object-after-e004", 4)
    act("choose", "StoryWhy")
    check("why-e004", 4, mode="why", png=True)
    seek(5, "Память")
    check("memory-original-e005", 5, mode="memory")
    act("arm", "B")
    check("memory-fork-e005", 5, view="BA", mode="memory", png=True)
    act("choose", "StorySource_E002")
    check("memory-source-e002", 2, view="BA", mode="memory")
    act("arm", "A")
    for step, name in ((4, "seek-forward-e004"), (2, "seek-back-e002"),
                       (4, "seek-forward-again-e004"), (2, "seek-back-again-e002")):
        seek(step)
        check(name, step, mode="timeline")
    act("orbit")
    check("linked-orbit", 2, mode="timeline", camera_move="both")
    act("camera_link")
    act("orbit")
    check("free-orbit", 2, mode="timeline", linked=False, camera_move="left")
    act("camera_link")
    check("relinked", 2, mode="timeline", camera_move="right")
    act("actor", [1, 0])
    check("actor-mother-e002", 2, mode="map", actor="B · Мама", png=True)
    seek(4, "Карта")
    check("actor-same-mother-e004", 4, mode="map", actor="B · Мама")
    act("step", "‹")
    check("actor-cleared-at-work-e003", 3, mode="map", actor="", png=True)
    act("actor", [1, 0])
    check("actor-colleague-e003", 3, mode="map", actor="B · Коллега", png=True)
    act("step", "‹")
    check("actor-cleared-at-home-e002", 2, mode="map", actor="")
    act("tab", "Событие")
    act("panel", "К исходной истории")
    check("return-canonical-e002", 2, canonical=True, view="A", saved=True)

    act, check, seek = run_builder()
    check("fresh-boot")
    act("entry")
    check("fresh-canonical-e001", 1, canonical=True, view="A", saved=True)
    act("open_saved", fork["id"])
    check("reopened-fork-e002", 2, png=True)
    seek(4, "Событие")
    check("reopened-consequences-e004", 4, png=True)
    return runs, original, fork


def check_trace(trace: dict, expected: dict, fork: dict, size: list[int]) -> list[dict]:
    results, previous = [], None
    object_history: dict[tuple, tuple] = {}
    for id_, want in expected.items():
        observed = trace.get(id_)
        errors: list[str] = []
        results.append({"id": id_, "expected": want, "observed": observed, "errors": errors})

        def check(value: Any, message: str) -> None:
            if not value:
                errors.append(message)

        if not observed:
            errors.append("checkpoint not reached")
            previous = None
            continue
        check(observed["size"] == size and not observed["playing"], "wrong resolution or expected pause missing")
        step = want["step"]
        if not step:
            check(observed["experiment"] == "LOCAL-v1.1" and observed["source"] == "ollama"
                  and observed["tab"] == "График" and observed["coverage"] and observed["tab_pressed"],
                  "default case did not start in integrated LOCAL-v1.1 coverage")
            continue
        if observed["source"] != "story":
            errors.append("RomanLife or story navigation did not enter the real story")
            continue
        check(observed["experiment"] == want["experiment"], "wrong canonical/fork experiment")
        check(observed["week"] == step, f"expected event E{step:03d}")
        check(observed["schedule_hash"] == want["schedule_hash"], "external schedule changed")
        check(not observed["error"], f"story UI error: {observed['error']}")
        check("Сценарий · симулятор, не Qwen" in observed["banner"], "story provenance mislabeled")
        check(observed["layout_ok"], "scene, two replies, or sidebar overlap or are clipped")
        check(observed["camera_linked"] == want["linked"], "unexpected camera link mode")
        check(observed["together"] == (len(want["rooms"]) == 2), "unexpected number of visible comparison rooms")
        if want["saved"]:
            check(observed["saved_menu_ids"] == [fork["id"]], "canonical saved menu does not list exactly this fork")
        if want["experiment"] == fork["id"]:
            fork_meta = {k: fork[k] for k in ("id", "base_record_id", "base_arm", "step", "action", "prefix_hash", "changed_steps")}
            check(observed["fork"] == fork_meta, "visible comparison loaded the wrong fork metadata")
        answer = not want["situation"]
        frame = 2 * (step - 1) + int(answer)
        check(observed["phase"] == ("Ответ" if answer else "Ситуация")
              and observed["hud"].startswith(f"Кадр {frame} /"), "timeline and phase indicator disagree")
        panel, mode = observed["panel"], want["mode"]
        row_left = want["rooms"][0]["row"]

        def exact_prompt(row):
            speaker, prompt = row["partner"], row["prompt_visible"]
            return prompt if not speaker or prompt.startswith(speaker + ":") else f"{speaker} · {prompt}"

        row_right = want["rooms"][-1]["row"]
        split_prompt = row_left["prompt_visible"] != row_right["prompt_visible"]
        shared = row_left["observation"] if split_prompt else exact_prompt(row_left)
        check(observed["prompt_hud"] == f"{row_left['event_id']}  /  {shared}",
              "shared scene footer misrepresents a branch-specific prompt")
        if mode == "timeline":
            check(observed["tab"] == "Шкала" and observed["timeline_selected"]
                  and observed["timeline_observation"] == row_left["observation"],
                  "timeline marker or its exact fixed observation is wrong")
        elif mode == "memory":
            check(observed["tab"] == "Память" and "Память Романа" in panel, "Memory tab missing")
            if step == 4:
                note = row_left["note"]["text"]
                check(any(note in label for label in panel) == answer,
                      "E004 note appeared before its creation or was missing after the reply")
            if step == 5:
                quote = row_left["memory_links"][0]["quote"]
                other_quote = want["rooms"][1]["row"]["memory_links"][0]["quote"]
                check(panel.count(f"«{quote}»") == 1
                      and not any(other_quote in label for label in panel)
                      and observed["source_button"] == ["StorySource_E002", "E002 ↗", "Исходная фраза"],
                      "memory quote is not exact or the clickable E002 source is missing")
        elif mode == "map":
            text = "\n".join(panel)
            check(observed["tab"] == "Карта" and "R-01  /  Роман" in panel, "Roman's relationship map missing")
            if want["actor"] is not None:
                details = [label.split(" · условная поза:", 1)[0] for label in panel if " · условная поза:" in label]
                check(details == ([want["actor"]] if want["actor"] else []),
                      f"actor focus transferred to another person or disappeared: {details!r}")
            if want["relation"] is not None:
                check(observed["relation"] == list(want["relation"]),
                      f"wrong visible relationship: {observed['relation']!r}")
                if want["relation"] == ("r", "b"):
                    detail = "Роман  →  Граница\nМожет попросить время на ответ"
                    check(any(label.startswith(detail) for label in observed["panel_unclipped"]),
                          "the opened relationship description scrolled out of view")
            elif want["actor"] is None:
                check(("после ответа в E004" if answer else "до ответа в E004") in text,
                      "relationship state did not follow the phase")
                check(("общая зона · прежний план снят" in text) == answer,
                      "post-reply item position in E004 was revealed at the wrong phase")
        elif mode == "why":
            check(observed["tab"] == "Событие" and "Почему отличается?" in panel, "Why panel did not open")
            if "Как было" in panel and "Мой вариант" in panel:
                a, b = panel.index("Как было"), panel.index("Мой вариант")
                for side, labels in (("base", panel[a + 1:b]), ("fork", panel[b + 1:])):
                    chain = want["why"][side]["events"]
                    evidence = [f"{r['event_id']} · {r['observation']}" for r in chain]
                    check([s for s in labels if s.startswith(("E002 · ", "E003 · ", "E004 · "))] == evidence
                          and all(r["decision"]["line"] in labels for r in chain),
                          f"Why shows the wrong {side} evidence chain")
            else:
                errors.append("Why does not label the original and user branch separately")
        else:
            check(observed["tab"] == "Событие", "Event tab missing")
            if step == 4 and len(want["rooms"]) == 2:
                labels = observed["panel_unclipped"] if mode == "event_unclipped" else panel
                check(all(any(label.endswith("\n" + room["row"]["prompt_visible"]) for label in labels)
                          for room in want["rooms"]), "E004 did not expose both exact consequence cards")
                if not answer:
                    check(not observed["why_enabled"]
                          and not any("Собственная заметка:" in label or "Предмет:" in label for label in panel),
                          "E004 exposed outcomes or its comparison before the reply")
        rooms = observed["rooms"]
        if len(rooms) == 2:
            check(rooms[0]["observation"] == rooms[1]["observation"], "comparison branches received different external observations")
            check(native.same_numeric_tree(rooms[0]["seconds"], rooms[1]["seconds"]), "comparison clocks disagree")
            same = native.same_numeric_tree(rooms[0]["camera"], rooms[1]["camera"])
            check(same == want["linked"], "linked camera projections differ or independent orbit was ignored")
            if want["camera_move"] and previous and len(previous["rooms"]) == 2:
                moves = [not native.same_numeric_tree(before["camera"], after["camera"])
                         for before, after in zip(previous["rooms"], rooms, strict=True)]
                check(moves == [want["camera_move"] in ("left", "both"), want["camera_move"] in ("right", "both")],
                      "native orbit or relink moved the wrong camera")
        check(len(rooms) == len(want["rooms"]), "wrong number of observable rooms")
        for i, (actual, desired) in enumerate(zip(rooms, want["rooms"])):
            row = desired["row"]
            side = desired["arm"]
            context = f"room {i} ({side})"
            for key, value in {
                "arm": side, "record_id": desired["record_id"], "week": step, "frame": frame,
                "event": row["event_id"], "location": row["location"], "line": row["decision"]["line"],
                "action": row["decision"]["action"], "observation": row["observation"],
                "context": row["prompt_visible"], "item": row["item"],
            }.items():
                check(actual[key] == value, f"{context} {key} mismatch")
            check(actual["visible_sets"] == [row["location"]], f"{context} does not show the actual location scenery")
            check(actual["visible"] and actual["reply_visible"] and actual["own_camera"] and bool(actual["camera"]),
                  f"{context} viewport or reply missing")
            expected_reply = (f"{side}  /  Роман   ·   {row['decision']['label']}\n{row['decision']['line']}"
                              if answer else f"{side}  /  Ситуация")
            check(actual["reply"] == expected_reply, f"{context} actual visible reply differs from its branch")
            check(actual["side_prompt"] == (exact_prompt(row) if split_prompt else None),
                  f"{context} companion line is missing, duplicated or attached to the wrong branch")
            if split_prompt:
                check(not actual["side_prompt_needs_scroll"] and not actual["reply_needs_scroll"],
                      f"{context} dialogue is clipped by default")
            guide = row["partner_id"] == "guide"
            roles = ["", "Роман", "Ведущий"] if guide else [row["partner"], "Роман", ""]
            check(actual["roles"] == roles and actual["visible_actors"] == ([1, 2] if guide else [0, 1])
                  and actual["visible_tags"] == [tag for tag in roles if tag]
                  and actual["labels"] == {"labels": 2, "outside_viewport": 0, "overlapping_pairs": 0},
                  f"{context} real cast or role labels missing/overlapping")
            place = desired["pose_item"]
            check(actual["prop_place"] == place and len(actual["props"]) == int(bool(place))
                  and actual["table"] == bool(place), f"{context} prop/place/table differs from journal")
            if place and len(actual["props"]) == 1:
                anchor = ([p + delta for p, delta in zip(actual["partner_hand"], [0, .05, .06], strict=True)]
                          if place == "partner" else [0, .83, -.38])
                check(native.same_numeric_tree(actual["props"][0], anchor, .02), f"{context} prop is at the wrong 3D anchor")
            object_key = (desired["record_id"], step, answer)
            actual_object = (actual["prop_place"], actual["table"], actual["props"])
            if object_key not in object_history:
                object_history[object_key] = actual_object
            else:
                previous_object = object_history[object_key]
                check(previous_object[:2] == actual_object[:2]
                      and native.same_numeric_tree(previous_object[2], actual_object[2]),
                      f"{context} prop changed after repeat seek to the same event/phase")
        previous = observed
    return results


def save_state(store: Path) -> dict[str, tuple[bytes, int, int]]:
    return {f.name: (f.read_bytes(), f.stat().st_mtime_ns, f.stat().st_ino) for f in store.glob("*.json")}


def run_size(temp: Path, size: str, timeout: float, output: Path, runs: list, fork: dict) -> bool:
    temp.mkdir()
    output.mkdir(parents=True, exist_ok=True)
    store = temp / "story-forks"
    project = native.make_probe_project(temp)
    # The unmodified production GDScript resolves its real Python bridge
    # relative to res://../psyforge. Preserve that layout in scratch.
    (temp / "psyforge").symlink_to(ROOT / "psyforge", target_is_directory=True)
    config = project / "project.godot"
    text = config.read_text(encoding="utf-8").replace("*res://pf150_observer.gd", "*res://pf150_story_probe.gd")
    config.write_text(text, encoding="utf-8")
    (project / "pf150_story_probe.gd").write_text(PROBE, encoding="utf-8")
    wrapper = temp / "godot-observed"
    wrapper.write_text(native.WRAPPER, encoding="utf-8")
    wrapper.chmod(0o700)
    xinput = temp / "input.py"
    xinput.write_text(native.XINPUT.replace('elif op in ("click",', WHEEL + 'elif op in ("click",', 1),
                      encoding="utf-8")
    spec = temp / "plan.json"
    env = {
        "GODOT_BIN": str(wrapper),
        "PF150_ENGINE": json.dumps([native.find_godot(), str(native.PROJECT), str(project)]),
        "PF150_PRIVATE_X11": "true", "PF150_PYTHON": sys.executable,
        "PF150_XINPUT": str(xinput), "PF150_PLAN": str(spec),
    }
    argv = ["xvfb-run", "-a", "-s", "-screen 0 2200x1300x24 -nolisten tcp",
            "env", *(f"{k}={v}" for k, v in env.items()),
            "./start-psyforge.sh", "case", "--story-save", str(store), "--resolution", size]
    errors, stages, pngs, pids = [], {}, {}, []
    image_size = [int(x) for x in size.split("x")]
    before: dict = {}
    for stage, (actions, expected) in zip(("create", "reopen"), runs, strict=True):
        if stage == "reopen" and not before:
            errors.append("no saved fork existed to reopen in a fresh process")
        capture = temp / stage
        capture.mkdir()
        spec.write_text(json.dumps({"actions": actions, "capture": str(capture)}, ensure_ascii=False), encoding="utf-8")
        try:
            completed = native.run_command(argv, temp, timeout)
            log, code = completed.stdout, completed.returncode
        except TimeoutExpired as exc:
            log, code = exc.output or "", -1
            if isinstance(log, bytes):
                log = log.decode("utf-8", "replace")
            errors.append(f"{stage} timed out after {timeout:g}s")
        native.write_evidence(output / (stage + ".log"), log.encode("utf-8"))
        trace, route_errors = native.parse_trace(log, code, expected)
        errors.extend(f"{stage}: {m}" for m in route_errors)
        stages[stage] = check_trace(trace, expected, fork, image_size)
        pid_set = {state["pid"] for state in trace.values() if "pid" in state}
        if len(pid_set) != 1:
            errors.append(f"{stage}: checkpoints not from one real Godot process")
        else:
            pids.append(pid_set.pop())
        for row in (op for op in actions if op.get("png")):
            name = row["id"] + ".png"
            path = capture / name
            data = path.read_bytes() if path.is_file() else b""
            if (len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n"
                    or list(struct.unpack(">II", data[16:24])) != image_size):
                errors.append(f"{stage}: missing or wrong-size screenshot {name}")
                continue
            native.write_evidence(output / name, data)
            pngs[row["id"]] = {"file": name, "size": image_size, "sha256": hashlib.sha256(data).hexdigest()}
        observed_store = save_state(store)
        name = f"{fork['id']}.json"
        if stage == "create":
            before = observed_store
            try:
                complete_fork = set(before) == {name} and json.loads(before[name][0]) == fork
            except ValueError:
                complete_fork = False
            if not complete_fork:
                errors.append("actual fork file differs from the canonical pointer, hash, and derived journal")
        elif before != observed_store:
            errors.append("fresh process rewrote or duplicated the persisted fork")
    if len(set(pids)) != 2:
        errors.append("persistence not observed across two distinct Godot processes")
    failures = [(row["id"], issue) for steps in stages.values() for row in steps for issue in row["errors"]]
    passed = not (errors or failures)
    result = {
        "status": "PASS" if passed else "FAIL", "size": image_size,
        "case": shlex.join(["./start-psyforge.sh", "case", "--story-save", "<scratch>/story-forks", "--resolution", size]),
        "input": "native X11/XTest on private Xvfb, actual lab_main script",
        "scope": "deterministic simulator, no model requests", "processes": pids,
        "expected_fork_id": fork["id"], "saved_fork": None, "rendered": pngs, "stages": stages, "errors": errors,
        "lab_main_sha256": hashlib.sha256((project / native.MAIN.removeprefix("res://")).read_bytes()).hexdigest(),
    }
    if before and f"{fork['id']}.json" in before:
        data, _, _ = before[f"{fork['id']}.json"]
        result["saved_fork"] = {"name": "saved-fork.json", "sha256": hashlib.sha256(data).hexdigest()}
        native.write_evidence(output / "saved-fork.json", data)
    native.write_evidence(output / "story.json", (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    print(f"PF150 STORY {size}: {result['status']} — {sum(map(len, stages.values()))} checkpoints; {output}", flush=True)
    for key, issue in failures:
        print(f"  {key}: {issue}", file=sys.stderr)
    for error in errors:
        print(f"  {error}", file=sys.stderr)
    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--resolution", action="append", choices=("850x620", "1152x720", "1920x1080"))
    parser.add_argument("--timeout", type=float, default=100, help="per-process timeout")
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be positive and finite")
    try:
        native.require(shutil.which("xvfb-run"), "xvfb-run missing; native story acceptance unverified")
        out = args.out.resolve()
        native.require(out.is_relative_to(native.OUT.resolve()), "evidence must be within PF150 OUT")
        runs, _, fork = plan()
        with tempfile.TemporaryDirectory(prefix="pf150-story-accept-") as directory:
            ok = True
            for size in dict.fromkeys(args.resolution or ("1152x720", "1920x1080")):
                evidence = out / size
                native.require(evidence.resolve() == evidence, f"evidence directory is redirected: {evidence}")
                ok = run_size(Path(directory) / size, size, args.timeout, evidence, runs, fork) and ok
            return 0 if ok else 1
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(f"PF150 STORY FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
