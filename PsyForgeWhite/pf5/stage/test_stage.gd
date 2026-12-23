extends SceneTree
## Native probe driver. Test state enters through render(); placement actions
## enter only through the actual window's X11 mouse and keyboard events.

const STAGE := preload("res://pf5/stage/stage.gd")
var _directory := ""
var _left := STAGE.new()
var _right := STAGE.new()
var _casts := {
	"guide_present": true, "placement_enabled": true,
	"figures": {
		"f1": {"x": 0.0, "z": 0.0, "yaw": 20.0, "label": "Я сейчас"},
		"f2": {"x": 1.34, "z": .30, "yaw": 355.0, "label": "Ожидание"},
	},
}
var _phase := "opening"
var _moves: Array[Dictionary] = []
var _rejects: Array[Dictionary] = []
var _picks: Array[String] = []
var _right_events := 0
var _camera_events := 0
var _last_report := ""
var _busy := false
var _last_command := ""


func _initialize() -> void:
	_start.call_deferred()


func _start() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--probe="):
			_directory = arg.trim_prefix("--probe=")
	if _directory.is_empty():
		quit(2)
		return
	root.title = "PF5 · isolated stage acceptance"
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	var frame := HBoxContainer.new()
	frame.add_theme_constant_override("separation", 6)
	root.add_child(frame)
	frame.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_left.render({})  # Also verify render before setup.
	_right.read_only = true
	_right.hide()
	frame.add_child(_left)
	frame.add_child(_right)
	_left.placement_requested.connect(func(x: float, z: float, yaw: float) -> void:
		_moves.append({"figure": _left.get_selected_figure(), "x": x, "z": z, "yaw": yaw}))
	_left.placement_attempt_rejected.connect(func(x: float, z: float, yaw: float, reason: String) -> void:
		_rejects.append({"x": x, "z": z, "yaw": yaw, "reason": reason}))
	_left.figure_selected.connect(func(id: String) -> void: _picks.append(id))
	_right.placement_requested.connect(func(_x: float, _z: float, _yaw: float) -> void: _right_events += 1)
	_right.placement_attempt_rejected.connect(func(_x: float, _z: float, _yaw: float, _reason: String) -> void: _right_events += 1)
	_right.figure_selected.connect(func(_id: String) -> void: _right_events += 1)
	_left.camera_changed.connect(func(y: float, p: float, z: float) -> void:
		_camera_events += 1
		_right.set_camera(y, p, z))
	await _settle()
	await _screenshot("opening")
	process_frame.connect(_tick)


func _tick() -> void:
	if _busy:
		return
	var source := FileAccess.get_file_as_string(_directory.path_join("command"))
	if not source.is_empty() and source != _last_command:
		_last_command = source
		_consume(source)
	else:
		_report()


func _consume(command: String) -> void:
	_busy = true
	match command:
		"cast":
			_left.render(_casts)
			_right.render(_casts)
			_right.show()
		"apply":
			if not _moves.is_empty():
				var had: Dictionary = _casts.figures.f2
				var move: Dictionary = _moves.back()
				for key in ["x", "z", "yaw"]:
					had[key] = move[key]
				_left.render(_casts)
		"release":
			var released := {
				"schema_version": "pf5.world/1", "world_id": "W1", "phase": "closed",
				"consent": "ended", "facts": {"guide_present": true},
				"figures": _casts.figures, "roles": {},
				"objects": {"time_card": {"status": "visible", "holder": "table"}},
				"events": [{"type": "release", "line": "", "outcome": {
					"released_bindings": [{"figure_id": "f1"}, {"figure_id": "f2"}],
				}}],
			}
			_left.render(released)
		"transfer":
			_left.render({"objects": {"time_card": {"holder": "client"}}, "animate_objects": true})
		"outside":
			var common := {"location": "Отделение", "guide_present": false, "chair_visible": false}
			var schedule := {"time_card": {"status": "schedule_changed", "holder": "notice_board"}}
			_left.render(common.merged({"objects": schedule.merged({
				"request": {"status": "received", "holder": "staff"},
				"receipt": {"status": "received", "holder": "client"},
			})}))
			_right.render(common.merged({"objects": schedule}))
		"replay":
			_left.render(_casts)
			_right.render(_casts)
		"done":
			print("PF5_STAGE_NATIVE_PASS")
			quit()
			return
	_phase = command
	await _settle()
	if command in ["cast", "preview", "apply", "release", "outside"]:
		await _screenshot(command)
	_busy = false
	_report()


func _settle() -> void:
	for i in range(5):
		await process_frame


func _screenshot(basename: String) -> void:
	await RenderingServer.frame_post_draw
	var error := root.get_texture().get_image().save_png(_directory.path_join(basename + ".png"))
	if error != OK:
		push_error("Cannot capture isolated stage proof: %s" % error_string(error))


func _point(stage: Control, global_point: Vector3) -> Array[float]:
	var rendered: Vector2 = stage.room.camera.unproject_position(global_point) * stage.size / Vector2(stage.viewport.size)
	var point: Vector2 = stage.get_global_rect().position + rendered
	var window := DisplayServer.window_get_position()
	return [point.x + window.x, point.y + window.y]


func _model_point(stage: Control, at: Vector3) -> Array[float]:
	return _point(stage, stage.room.to_global(at))


func _head_point(stage: Control, index: int) -> Array[float]:
	return _point(stage, stage.room.people[index].head.global_position)


func _control_point(control: Control) -> Array[float]:
	var point := control.get_global_rect().get_center() + Vector2(DisplayServer.window_get_position())
	return [point.x, point.y]


func _tags(stage: Control) -> Dictionary:
	var tags := {}
	var rects: Array[Rect2] = []
	var overlap := 0
	var overflow := 0
	var bounds := Rect2(Vector2.ZERO, stage.size)
	for id in stage._tags:
		var badge: Control = stage._tags[id]
		if not badge.visible:
			continue
		tags[id] = badge.get_child(0).text
		var box := badge.get_rect()
		if not bounds.encloses(box):
			overflow += 1
		for earlier in rects:
			if box.intersects(earlier):
				overlap += 1
		rects.append(box)
	return {"labels": tags, "overlap": overlap, "overflow": overflow}


func _room_probe(stage: Control) -> Dictionary:
	var props := {}
	for id in stage.room.object_nodes:
		var item: Node3D = stage.room.object_nodes[id]
		if item.visible:
			props[id] = [
				item.position.x, item.position.y, item.position.z,
				stage._objects[id].holder,
			]
	var f2: Node3D = stage.room.people[1].root
	var footer: Rect2 = stage._footer.get_rect()
	var card: Node3D = stage.room.object_nodes["time_card"]
	return {
		"f1": stage.figure_pose("f1"), "f2": stage.figure_pose("f2"),
		"node_f2": [f2.position.x, f2.position.z, fposmod(f2.rotation_degrees.y, 360.0)] if f2.visible else [],
		"tags": _tags(stage), "chair": stage.room.empty_chair.visible,
		"props": props, "relation": stage.relation("f1", "f2"),
		"selected": stage.get_selected_figure(), "preview": stage._previewing,
		"candidate": [stage._preview_at.x, stage._preview_at.y, stage._preview_yaw] if stage._previewing else [],
		"ghost": stage.room.people[stage.ROOM.GHOST].root.visible,
		"ring": stage.room.ring.visible, "status": stage._status.text,
		"footer": [footer.position.x, footer.position.y, footer.size.x, footer.size.y] if stage._footer.visible else [],
		"pane_size": [stage.size.x, stage.size.y],
		"card_to_hand": card.position.distance_to(stage.room.hand(stage.ROOM.CLIENT)),
	}


func _report() -> void:
	var size := DisplayServer.window_get_size()
	var result := {
		"phase": _phase, "window": int(DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE)),
		"size": [size.x, size.y], "left": _room_probe(_left), "right": _room_probe(_right),
		"separate_worlds": _left.viewport.find_world_3d() != _right.viewport.find_world_3d(),
		"moves": _moves, "rejects": _rejects, "picks": _picks,
		"right_events": _right_events, "camera_events": _camera_events,
		"targets": {
			"f2": _head_point(_left, 1),
			"right_f2": _head_point(_right, 1),
			"floor": _model_point(_left, Vector3(1.30, 0, 1.27)),
			"occupied": _model_point(_left, Vector3.ZERO),
			"chair": _model_point(_left, Vector3(0, 0, -1.35)),
			"outside": _model_point(_left, Vector3(0, 0, 2.45)),
			"confirm": _control_point(_left._confirm),
		},
	}
	var serialized := JSON.stringify(result)
	if serialized == _last_report:
		return
	_last_report = serialized
	var filename := _directory.path_join("observation")
	var file := FileAccess.open(filename + ".tmp", FileAccess.WRITE)
	file.store_string(serialized)
	file.close()
	DirAccess.rename_absolute(filename + ".tmp", filename)
