extends SubViewportContainer

signal focused(role: int)
signal camera_changed(yaw: float, pitch: float, zoom: float)

const ROOM := preload("res://pf4_room/case_room.gd")
var viewport := SubViewport.new()
var room := ROOM.new()
var labels: Array[Label] = []
var dragging := false
var chrome := true


func _ready() -> void:
	stretch = true
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	mouse_filter = Control.MOUSE_FILTER_STOP
	viewport.own_world_3d = true
	viewport.render_target_update_mode = SubViewport.UPDATE_WHEN_VISIBLE
	viewport.msaa_3d = Viewport.MSAA_2X
	add_child(viewport)
	room.embedded = true
	viewport.add_child(room)
	for i in range(5):
		var tag := Label.new()
		tag.add_theme_font_size_override("font_size", 14)
		tag.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		tag.add_theme_color_override("font_color", Color("#203044"))
		tag.add_theme_color_override("font_outline_color", Color("#f3f6fb"))
		tag.add_theme_constant_override("outline_size", 6)
		tag.mouse_filter = Control.MOUSE_FILTER_IGNORE
		tag.z_index = 1
		add_child(tag)
		labels.append(tag)
	clip_contents = true
	resized.connect(_refresh, CONNECT_DEFERRED)
	viewport.size_changed.connect(_refresh, CONNECT_DEFERRED)


func set_record(data: Dictionary) -> bool:
	var ok := room.load_record(data, true)
	room.set_process(false)
	if ok:
		_refresh()
	return ok


func show_step(arm: String, step: int, role: int) -> void:
	if room.frames.is_empty():
		return
	room.branch = arm
	room.selected = role
	room.snap_to_step(step)
	_update_tags()


func show_phase(step: int, fraction: float) -> void:
	room.seconds = (step + clampf(fraction, 0.0, 0.99)) * room.TIMING.BEAT
	room.update_scene(0.0)
	_update_tags()


func _refresh() -> void:
	if room.frames.is_empty():
		return
	room.configure_viewport(viewport.size.x, viewport.size.y)
	room.update_scene(0.0)
	_update_tags()


func set_camera(yaw_value: float, pitch_value: float, zoom_value: float) -> void:
	room.yaw = yaw_value
	room.pitch = pitch_value
	room.zoom = zoom_value
	_refresh()


func _update_tags() -> void:
	if size.x < 30 or size.y < 30:
		return
	var placed: Array[Rect2] = []
	for i in range(labels.size()):
		var label := labels[i]
		label.text = room.display_role(i)
		if label.text == "" or not room.people[i].root.visible or (i >= 3 and size.x < 275):
			label.hide()
			continue
		label.reset_size()
		var head: Node3D = room.people[i].head
		var at := room.screen_point(head.global_position + Vector3.UP * 0.27)
		var rect := Rect2(at - Vector2(label.size.x / 2.0, label.size.y + 6.0), label.size)
		for n in range(6):
			rect.position = rect.position.clamp(Vector2(5, 6), Vector2(size.x - rect.size.x - 6, size.y - rect.size.y - 6).max(Vector2(5, 6)))
			var clash := false
			for previous in placed:
				if previous.grow(3).intersects(rect):
					clash = true
					break
			if not clash:
				break
			rect.position.y -= rect.size.y + 4
		label.position = rect.position
		label.visible = chrome and Rect2(Vector2.ZERO, size).has_point(at)
		if label.visible:
			placed.append(rect)


func label_layout() -> Dictionary:
	var overlap := 0
	var overflow := 0
	var visible_count := 0
	for i in range(labels.size()):
		if not labels[i].visible:
			continue
		visible_count += 1
		var rect := labels[i].get_rect()
		if not Rect2(Vector2.ZERO, size).encloses(rect):
			overflow += 1
		for j in range(i):
			if labels[j].visible and labels[j].get_rect().intersects(rect):
				overlap += 1
	return {"labels": visible_count, "overlapping_pairs": overlap, "outside_viewport": overflow}


func _gui_input(event: InputEvent) -> void:
	if room.frames.is_empty():
		return
	if event is InputEventMouseButton:
		if event.button_index in [MOUSE_BUTTON_RIGHT, MOUSE_BUTTON_MIDDLE]:
			dragging = event.pressed
			accept_event()
		elif event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
			var zoom := clampf(room.zoom * (1.09 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 1.0 / 1.09), 0.65, 1.8)
			camera_changed.emit(room.yaw, room.pitch, zoom)
			accept_event()
		elif event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
			for i in range(labels.size()):
				var person: Dictionary = room.people[i]
				if not person.root.visible:
					continue
				var head := room.screen_point(person.head.global_position)
				var feet := room.screen_point(person.root.global_position)
				var hit := Rect2(head - Vector2(18, 12), Vector2(36, 24)).expand(feet + Vector2(14, 8)).expand(feet - Vector2(14, 0))
				if hit.has_point(event.position) or (labels[i].visible and labels[i].get_rect().has_point(event.position)):
					focused.emit(i)
					accept_event()
					break
	elif event is InputEventMouseMotion and dragging:
		camera_changed.emit(room.yaw - event.relative.x * 0.008, clampf(room.pitch + event.relative.y * 0.006, 0.22, 1.55), room.zoom)
		accept_event()
