extends Control
## Embeddable native PF5 stage. Instantiate with preload(...).new(), add as a
## Container child, then render(snapshot); render before _ready also works.
## The host owns the journal, permissions and acceptance of all proposals.
##
## Snapshot keys (complete projection, not a patch; all keys optional):
##   client_present: bool = true; guide_present: bool = false.
##   chair_visible: bool = true (false by default in an "Отделение" view).
##   client_label: String = "Энди"; guide_label: String = "Ведущая".
##   active_speaker: String = "" ("client", "guide", or a visible figure id).
##   location: String = "Кабинет" (presentation tag; no implied events).
##   figures: Dictionary = {}. At most three entries keyed by stable physical
##     figure id. Each value: {x: 0.0, z: 0.0, yaw: 0.0, label: "",
##     visible: true, placeable: true, blocks: true}. x/z are room-local
##     metres on y=0, yaw is degrees normalized to [0, 360), 0 toward +z (the
##     legacy model's forward), positive turns toward +x. Empty label means
##     "Фигура N" and removes the role name; omit an entry to hide it.
##   selected_figure: String = "" (first placeable when placement is enabled;
##     previous selection remains if the key is omitted and id is still valid).
##   placement_enabled: bool = false; read_only: bool = false.
##     The read_only property also locks input regardless of the snapshot.
##   objects: Dictionary = {"time_card": {"holder": "table"}}. Allowed ids:
##     time_card, request, receipt, sheet, envelope. Values:
##     {holder: "table", status: "", label: "", visible: true}.
##     Holder "client", "guide", or a visible figure id follows its hand;
##     "table", "staff", "notice_board", or "channel" uses a support slot;
##     "none"/unknown hides the item; contents of a sealed envelope stay hidden.
##     Only the snapshot can reveal a receipt; nothing is inferred from requests.
##     Explicit {} hides all props. `label` overrides the displayed name.
##   animate_objects: bool = false (opt in only for live, sequential steps).
##     Replay, load and comparison should snap with the default.
##   feedback: String = "" (optional reducer rejection/explanation).
##   For `schema_version == "pf5.world/1"` the reducer snapshot is accepted
##     directly: figures are visible only when nominated/accepted/released
##     (the latter at the release frame); only placed figures block. The
##     stage derives guide, editing, labels and props from that projection.
##
## Input: click a mannequin or use 1–3 to select; click/drag the floor to preview;
## arrows/WASD move, Q/E turn, Enter or «Подтвердить» emits a proposal, Escape
## or «Отмена» clears it. Right/middle drag and wheel orbit/zoom.
## Use get_selected_figure() (or figure_selected) to associate the three
## placement_requested arguments with the physical figure id. Confirming an
## invalid preview emits placement_rejected(reason) and the separate
## placement_attempt_rejected(x,z,yaw,reason) journal hook. The stage does
## not update accepted poses without a fresh snapshot from the host.

signal placement_requested(x: float, z: float, yaw: float)
signal placement_rejected(reason: String)
signal placement_attempt_rejected(x: float, z: float, yaw: float, reason: String)
signal figure_selected(id: String)
signal camera_changed(yaw: float, pitch: float, zoom: float)

const ROOM := preload("res://pf5/stage/room.gd")
const MOVE_STEP := .15
const TURN_STEP := 15.0
const PHYSICAL_IDS := ["f1", "f2", "f3"]
const OBJECT_NAMES := {
	"time_card": "Карточка времени",
	"request": "Запрос",
	"receipt": "Получено",
	"sheet": "Лист",
	"envelope": "Конверт",
}
const WORLD_OBJECT_STATES := {
	"changed": "Изменено", "schedule_changed": "Время изменилось",
	"requested": "Запрошено", "sent": "Отправлено", "submitted": "Отправлено",
	"received": "Получено", "undelivered": "Не доставлено", "blank": "Чистый",
	"blank_kept": "Чистый", "draft": "Черновик", "sealed": "Запечатано",
	"confirmed": "Подтверждено", "available": "", "visible": "",
}
const SUPPORTS := ["table", "staff", "notice_board", "channel"]

@export var read_only := false:
	set(value):
		read_only = value
		if _setup_complete:
			_reset_preview()
			_notice = ""
			_refresh_selection()
			_refresh_status()
			_refresh_tags()

var room := ROOM.new()
var viewport := SubViewport.new()
var _surface := SubViewportContainer.new()
var _snapshot: Dictionary = {}
var _figures: Dictionary = {}
var _figure_slots: Dictionary = {}
var _objects: Dictionary = {}
var _transfers: Dictionary = {}
var _tags: Dictionary = {}
var _location: Label
var _footer: PanelContainer
var _status: Label
var _confirm: Button
var _cancel: Button
var _selected_id := ""
var _preview_at := Vector2.ZERO
var _preview_yaw := 0.0
var _previewing := false
var _orbit_drag := false
var _floor_drag := false
var _notice := ""
var _camera_yaw := -.15
var _camera_pitch := .58
var _camera_zoom := 1.0
var _camera_pending := false
var _setup_complete := false


func _ready() -> void:
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	clip_contents = true
	focus_mode = Control.FOCUS_ALL
	mouse_filter = Control.MOUSE_FILTER_STOP

	_surface.name = "StageSurface"
	_surface.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_surface.stretch = true
	add_child(_surface)
	_surface.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	viewport.name = "StageViewport"
	viewport.own_world_3d = true
	viewport.gui_disable_input = true
	viewport.msaa_3d = Viewport.MSAA_2X
	viewport.render_target_update_mode = SubViewport.UPDATE_WHEN_VISIBLE
	_surface.add_child(viewport)
	room.name = "Room"
	viewport.add_child(room)

	_build_overlay()
	viewport.size_changed.connect(_queue_camera)
	resized.connect(_queue_camera)
	_setup_complete = true
	render(_snapshot)
	_queue_camera()


func render(state: Dictionary) -> void:
	_snapshot = state.duplicate(true)
	if not _setup_complete:
		return
	if state.get("schema_version") == "pf5.world/1":
		_snapshot = _stage_projection(state)
	_set_frame()


func _stage_projection(state: Dictionary) -> Dictionary:
	var projected := {}
	var figures: Dictionary = state.get("figures", {})
	var facts: Dictionary = state.get("facts", {})
	var roles: Dictionary = state.get("roles", {})
	var nominees: Dictionary = state.get("nomination", {})
	var phase := str(state.get("phase", ""))
	var world := str(state.get("world_id", "W1"))
	var events: Array = state.get("events", [])
	var latest: Dictionary = events.back() if not events.is_empty() else state.get("event", {})
	var outcome: Variant = latest.get("outcome")
	var released := {}
	if outcome is Dictionary:
		for binding in outcome.get("released_bindings", []):
			released[str(binding.get("figure_id", ""))] = true
	projected["figures"] = {}
	for id in figures:
		var pose: Dictionary = figures[id]
		if not roles.has(id) and not released.has(id) and nominees.get(id, {}).get("status") != "nominated":
			continue
		projected.figures[id] = {
			"x": pose.get("x"), "z": pose.get("z"), "yaw": pose.get("yaw"),
			"label": pose.get("label", "") if roles.has(id) else "",
			"placeable": roles.has(id), "blocks": bool(pose.get("placed", false)),
		}
	projected["objects"] = state.get("objects", {})
	projected["placement_enabled"] = phase in ["placement", "space"] and state.get("consent") == "granted"
	if state.has("actions"):
		projected.placement_enabled = projected.placement_enabled and state.actions.any(
			func(action: Dictionary) -> bool: return action.get("id") == "preview_placement")
	projected["guide_present"] = world != "W2" and bool(facts.get("guide_present", false))
	projected["chair_visible"] = world != "W2"
	projected["location"] = "Отделение" if world == "W2" else "Кабинет"
	projected["active_speaker"] = latest.get("actor_id", "") if not str(latest.get("line", "")).is_empty() else ""
	# Explicit host metadata can override view options, but cannot enable edits
	# when the direct reducer snapshot doesn't allow spatial actions.
	for key in ["active_speaker", "location", "client_present", "client_label", "guide_label",
			"guide_present", "chair_visible", "selected_figure", "read_only", "animate_objects", "feedback"]:
		if state.has(key):
			projected[key] = state[key]
	projected.placement_enabled = projected.placement_enabled and bool(state.get("placement_enabled", true))
	return projected


func _set_frame() -> void:
	_reset_preview()
	_notice = ""
	_location.text = str(_snapshot.get("location", "Кабинет"))
	room.people[ROOM.CLIENT].root.visible = bool(_snapshot.get("client_present", true))
	room.people[ROOM.GUIDE].root.visible = bool(_snapshot.get("guide_present", false))
	var waiting_room := not _location.text.begins_with("Отделение")
	room.empty_chair.visible = bool(_snapshot.get("chair_visible", waiting_room)) and not room.people[ROOM.GUIDE].root.visible

	_figures.clear()
	_figure_slots.clear()
	var was_shown := {}
	for i in range(ROOM.FIGURE_COUNT):
		was_shown[i] = room.people[i].root.visible
		room.people[i].root.hide()
	var raw: Variant = _snapshot.get("figures", {})
	if raw is Dictionary:
		var ids: Array[String] = []
		for key in raw:
			if key is String and key not in ["", "client", "guide", "none", "chair"] + SUPPORTS \
					and raw[key] is Dictionary and bool(raw[key].get("visible", true)):
				ids.append(key)
		ids.sort()
		var reserved := {}
		for id in ids:
			var slot := PHYSICAL_IDS.find(id)
			if slot >= 0:
				reserved[slot] = true
		for id in ids:
			var data: Dictionary = raw[id]
			var i := PHYSICAL_IDS.find(id)
			if i < 0:
				for candidate in range(ROOM.FIGURE_COUNT):
					if not reserved.has(candidate):
						i = candidate
						reserved[i] = true
						break
				if i < 0:
					continue
			var actor: Node3D = room.people[i].root
			var at := Vector2(_number(data.get("x")), _number(data.get("z")))
			var degrees := _degrees(_number(data.get("yaw")))
			var label := str(data.get("label", "")).strip_edges()
			var target := Vector3(at.x, 0.0, at.y)
			var was_visible := bool(was_shown.get(i, false))
			actor.show()
			_glide_actor(id, actor, target, degrees, was_visible)
			_figure_slots[id] = i
			_figures[id] = {
				"at": at, "yaw": degrees, "placeable": bool(data.get("placeable", true)),
				"blocks": bool(data.get("blocks", data.get("placed", true))),
				"label": "Фигура %d" % (i + 1) if label.is_empty() else label,
			}
	_selected_id = str(_snapshot.get("selected_figure", _selected_id))
	if not _figures.has(_selected_id) or (not _snapshot.has("selected_figure") and not _is_placeable(_selected_id)):
		_selected_id = ""
	if _can_place() and not _is_placeable(_selected_id):
		_selected_id = ""
		for id in _figures:
			if _is_placeable(id):
				_selected_id = id
				break
	_render_objects()
	_refresh_selection()
	_refresh_status()
	_refresh_tags()


var _glides: Dictionary = {}
var _gliding := false


func _process(_delta: float) -> void:
	if _gliding:
		_refresh_tags()


func _glide_actor(id: String, actor: Node3D, target: Vector3, degrees: float, was_visible: bool) -> void:
	if _glides.has(id) and _glides[id] is Tween:
		(_glides[id] as Tween).kill()
	var glide := bool(_snapshot.get("glide", false)) and was_visible and actor.position.distance_to(target) > 0.08
	if not glide:
		actor.position = target
		actor.rotation_degrees.y = degrees
		_glides.erase(id)
		_gliding = not _glides.is_empty()
		return
	var tween := create_tween().set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
	var distance := actor.position.distance_to(target)
	var seconds := clampf(distance * 1.7, 2.4, 6.5)
	tween.tween_property(actor, "position", target, seconds)
	tween.parallel().tween_property(actor, "rotation_degrees:y", degrees, minf(seconds, 2.2))
	tween.finished.connect(func() -> void:
		_glides.erase(id)
		_gliding = not _glides.is_empty()
	)
	_glides[id] = tween
	_gliding = true


func live_xz(id: String) -> Vector2:
	if not _figure_slots.has(id):
		return Vector2.ZERO
	var body: Node3D = room.people[_figure_slots[id]].root
	return Vector2(body.position.x, body.position.z)


func set_figure_label(id: String, text: String) -> void:
	if not _figures.has(id):
		return
	_figures[id].label = text
	_refresh_tags()


func get_selected_figure() -> String:
	return _selected_id


func figure_pose(id: String) -> Dictionary:
	if not _figures.has(id):
		return {}
	var pose: Dictionary = _figures[id]
	return {"x": pose.at.x, "z": pose.at.y, "yaw": pose.yaw, "label": pose.label}


func relation(first: String, second: String) -> Dictionary:
	if first == second or not _figures.has(first) or not _figures.has(second):
		return {}
	# Measure the visible models in their own floor. No camera or viewport
	# transform participates, including when two rooms are shown side by side.
	var a: Node3D = room.people[_figure_slots[first]].root
	var b: Node3D = room.people[_figure_slots[second]].root
	var a_yaw := atan2(a.basis.z.x, a.basis.z.z)
	var b_yaw := atan2(b.basis.z.x, b.basis.z.z)
	var delta := Vector2(b.position.x - a.position.x, b.position.z - a.position.z)
	return {"distance": delta.length(), "relative_yaw": wrapf(rad_to_deg(b_yaw - a_yaw), -180.0, 180.0)}


func set_camera(yaw: float, pitch: float, zoom: float) -> void:
	_camera_yaw = wrapf(yaw, -PI, PI)
	_camera_pitch = clampf(pitch, .22, 1.48)
	_camera_zoom = clampf(zoom, .65, 1.8)
	if _setup_complete:
		_update_camera()


func placement_error(x: float, z: float, figure_id: String = "") -> String:
	if not is_finite(x) or not is_finite(z) or absf(x) > ROOM.LIMIT.x or absf(z) > ROOM.LIMIT.y:
		return "Точка вне границы площадки."
	var at := Vector2(x, z)
	if at.distance_to(ROOM.CHAIR_AT) < ROOM.CHAIR_CLEARANCE:
		return "Точка пересекается с креслом."
	var selected := _selected_id if figure_id.is_empty() else figure_id
	for id in _figures:
		if id != selected and _figures[id].blocks and at.distance_to(_figures[id].at) < ROOM.FIGURE_CLEARANCE:
			return "Точка занята: %s." % _figures[id].label
	return ""


func _number(value: Variant) -> float:
	if (value is int or value is float) and is_finite(float(value)):
		return float(value)
	return 0.0


func _degrees(value: float) -> float:
	return fposmod(value, 360.0)


func _is_locked() -> bool:
	return read_only or bool(_snapshot.get("read_only", false))


func _can_place() -> bool:
	return not _is_locked() and bool(_snapshot.get("placement_enabled", false))


func _is_placeable(id: String) -> bool:
	return _figures.has(id) and bool(_figures[id].placeable)


func _render_objects() -> void:
	for tween in _transfers.values():
		tween.kill()
	_transfers.clear()
	var previous := _objects
	_objects = {}
	var raw: Variant = _snapshot.get("objects", {"time_card": {"holder": "table"}})
	var held: Dictionary = {}
	var supports: Dictionary = {}
	if raw is Dictionary:
		for id in ROOM.OBJECTS:
			if not raw.get(id) is Dictionary:
				continue
			var data: Dictionary = raw[id]
			var status := str(data.get("status", "")).strip_edges()
			if not bool(data.get("visible", true)) or status in ["absent", "deleted"]:
				continue
			var holder := str(data.get("holder", "table"))
			var slot := _actor_slot(holder)
			if slot < 0 and holder not in SUPPORTS:
				continue
			var layer := 0
			if slot >= 0:
				if not room.people[slot].root.visible:
					continue
				layer = int(held.get(slot, 0))
				held[slot] = layer + 1
			else:
				supports[holder] = true
			var title := str(data.get("label", "")).strip_edges()
			if title.is_empty():
				title = OBJECT_NAMES[id]
			status = str(WORLD_OBJECT_STATES.get(status, status))
			var label := title if status.is_empty() or status == title else "%s · %s" % [title, status]
			_objects[id] = {"holder": holder, "slot": slot, "label": label, "layer": layer}

	var active := _actor_slot(str(_snapshot.get("active_speaker", "")))
	for i in range(ROOM.GHOST):
		room.posture(i, active == i and room.people[i].root.visible, held.has(i))
	room.table.visible = supports.has("table") or supports.has("staff") or supports.has("channel") or _location.text.begins_with("Кабинет")
	room.notice_board.visible = supports.has("notice_board")
	for id in ROOM.OBJECTS:
		var item: Node3D = room.object_nodes[id]
		if not _objects.has(id):
			item.hide()
			continue
		var info: Dictionary = _objects[id]
		var slot: int = info.slot
		var target := _object_target(id, info)
		var hand_yaw: float = room.people[slot].root.rotation.y if slot >= 0 else 0.0
		item.show()
		item.rotation.y = hand_yaw
		# Transfers are presentation only, never persisted. Replay immediately
		# snaps, and there is not a second copy on the source support/hand.
		if bool(_snapshot.get("animate_objects", false)) and previous.has(id) and previous[id].holder != info.holder:
			var middle := item.position.lerp(target, .55) + Vector3.UP * .12
			var tween := create_tween().set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
			tween.tween_property(item, "position", middle, .125)
			tween.tween_property(item, "position", target, .155)
			_transfers[id] = tween
		else:
			item.position = target


func _object_target(id: String, info: Dictionary) -> Vector3:
	return room.hand(info.slot) + Vector3.UP * .037 * int(info.layer) if int(info.slot) >= 0 else room.object_support(id, info.holder)


func _actor_slot(id: String) -> int:
	match id:
		"client": return ROOM.CLIENT
		"guide": return ROOM.GUIDE
		_: return int(_figure_slots.get(id, -1))


func _refresh_selection() -> void:
	var active := _actor_slot(_selected_id if not _selected_id.is_empty() else str(_snapshot.get("active_speaker", "")))
	room.placement_outline.visible = _can_place() and _is_placeable(_selected_id)
	if active >= 0 and room.people[active].root.visible:
		room.ring.position = room.people[active].root.position
		room.ring.show()
	else:
		room.ring.hide()


func _build_overlay() -> void:
	var location_box := _chip()
	location_box.name = "LocationBadge"
	add_child(location_box)
	location_box.position = Vector2(10.0, 10.0)
	_location = _label()
	_location.add_theme_font_size_override("font_size", 15)
	location_box.add_child(_location)

	_footer = _chip()
	_footer.name = "PlacementHelp"
	add_child(_footer)
	_footer.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	_footer.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_footer.offset_left = 8.0
	_footer.offset_right = -8.0
	_footer.offset_bottom = -8.0
	var content := VBoxContainer.new()
	content.mouse_filter = Control.MOUSE_FILTER_IGNORE
	content.add_theme_constant_override("separation", 3)
	_footer.add_child(content)
	_status = _label()
	_status.name = "PlacementStatus"
	_status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	content.add_child(_status)
	var controls := HBoxContainer.new()
	controls.mouse_filter = Control.MOUSE_FILTER_IGNORE
	controls.add_theme_constant_override("separation", 6)
	content.add_child(controls)
	_confirm = Button.new()
	_confirm.name = "ConfirmPlacement"
	_confirm.text = "Подтвердить"
	_confirm.tooltip_text = "Подтвердить постановку (Enter)"
	_confirm.focus_mode = Control.FOCUS_NONE
	_confirm.pressed.connect(_confirm_preview)
	controls.add_child(_confirm)
	_cancel = Button.new()
	_cancel.name = "CancelPlacement"
	_cancel.text = "Отмена"
	_cancel.tooltip_text = "Отменить предварительную постановку (Esc)"
	_cancel.focus_mode = Control.FOCUS_NONE
	_cancel.pressed.connect(_cancel_preview)
	controls.add_child(_cancel)


func _label() -> Label:
	var label := Label.new()
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	label.add_theme_font_size_override("font_size", 14)
	label.add_theme_color_override("font_color", Color("#203940"))
	return label


func _chip() -> PanelContainer:
	var chip := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = Color("#f5f7f3f2")
	style.border_color = Color("#acbcbd")
	style.set_border_width_all(1)
	style.set_corner_radius_all(7)
	style.content_margin_left = 9.0
	style.content_margin_right = 9.0
	style.content_margin_top = 4.0
	style.content_margin_bottom = 4.0
	chip.add_theme_stylebox_override("panel", style)
	chip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return chip


func _refresh_status() -> void:
	var enabled := _can_place() and _is_placeable(_selected_id)
	var problem := placement_error(_preview_at.x, _preview_at.y) if _previewing else ""
	_confirm.visible = enabled and _previewing
	_confirm.disabled = not problem.is_empty()
	_cancel.visible = _confirm.visible
	if _previewing:
		var pose := "x %.2f · z %.2f · %d°" % [_preview_at.x, _preview_at.y, roundi(_preview_yaw)]
		_status.text = "%s  %s" % [problem if not problem.is_empty() else "Предварительно.", pose]
	elif not _notice.is_empty():
		_status.text = _notice
	elif not str(_snapshot.get("feedback", "")).is_empty():
		_status.text = str(_snapshot.feedback)
	elif enabled:
		_status.text = "%s · Пол / стрелки · Q/E — поворот" % _figures[_selected_id].label
	elif _is_locked():
		_status.text = "Только просмотр"
	else:
		_status.text = ""
	_footer.visible = not _status.text.is_empty() and float(_snapshot.get("view_size", -1.0)) < 0.0
	_status.tooltip_text = _status.text
	_footer.offset_top = _footer.offset_bottom - (64.0 if _previewing else 30.0)


func _refresh_tags() -> void:
	var specs: Array[Dictionary] = []
	var reservations: Array[Rect2] = []
	var inner := Rect2(Vector2(5.0, 5.0), (size - Vector2(10.0, 10.0)).max(Vector2.ZERO))
	if inner.size.x < 40.0 or inner.size.y < 40.0:
		return
	for tag in _tags.values():
		tag.hide()
	var viewport_scale := size / Vector2(viewport.size).max(Vector2.ONE)
	var active := str(_snapshot.get("active_speaker", ""))
	for id in ["client", "guide"] + _figures.keys():
		var i := _actor_slot(id)
		if not room.people[i].root.visible:
			continue
		var title := str(_snapshot.get(id + "_label", "Энди" if id == "client" else "Ведущая")) if i >= ROOM.CLIENT else str(_figures[id].label)
		var head: Node3D = room.people[i].head
		specs.append({"key": "actor/" + id, "text": ("• " if id == active else "") + title,
			"anchor": head.global_position + Vector3.UP * .32, "priority": 0.0})
	if room.empty_chair.visible:
		specs.append({"key": "chair", "text": "Пустое кресло",
			"anchor": room.to_global(room.empty_chair.position + Vector3.UP * 1.30), "priority": 0.0})
	for id in ROOM.OBJECTS:
		if not _objects.has(id):
			continue
		var node: Node3D = room.object_nodes[id]
		var target := _object_target(id, _objects[id])
		specs.append({"key": "object/" + id, "text": str(_objects[id].label), "priority": 17.0,
			"anchor": room.to_global(target + Vector3.UP * (.39 if node.visible else 0.0))})
	reservations.append((_location.get_parent() as PanelContainer).get_rect().grow(4.0))
	if _footer.visible:
		reservations.append(Rect2(7.0, size.y + _footer.offset_top, size.x - 14.0, -_footer.offset_top).grow(3.0))
	# Rebuild from the complete frame; old role/object labels are never retained.
	for spec in specs:
		var key: String = spec.key
		if str(spec.text).is_empty():
			continue
		if not _tags.has(key):
			var holder := _chip()
			holder.name = "Tag_" + key.replace("/", "_").validate_node_name()
			holder.z_index = 1
			holder.add_child(_label())
			add_child(holder)
			_tags[key] = holder
		var badge: PanelContainer = _tags[key]
		var label: Label = badge.get_child(0)
		label.text = spec.text
		label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		var font := label.get_theme_font("font")
		var font_size := label.get_theme_font_size("font_size")
		var width := minf(font.get_string_size(label.text, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size).x + 20.0, inner.size.x)
		var dimensions := Vector2(width, float(font_size) + 13.0)
		var anchor := room.camera.unproject_position(spec.anchor) * viewport_scale
		if not inner.has_point(anchor) or room.camera.is_position_behind(spec.anchor):
			continue
		var origin := anchor - Vector2(width * .5, dimensions.y + 3.0 - float(spec.priority))
		badge.size = dimensions
		for offset in [Vector2.ZERO, Vector2(0, -30), Vector2(0, 31), Vector2(-width * .53, -30), Vector2(width * .53, -30), Vector2(0, -60), Vector2(-width * .67, 25), Vector2(width * .67, 25)]:
			var at: Vector2 = (origin + offset).clamp(inner.position, (inner.end - dimensions).max(inner.position))
			var rect := Rect2(at, dimensions)
			var available := true
			for used in reservations:
				if used.grow(3.0).intersects(rect):
					available = false
					break
			if available:
				badge.position = at
				badge.show()
				reservations.append(rect)
				break
	# Render snapshots can contain arbitrary local ids. Keep only the badges
	# that belong to this projection rather than caching other branches' names.
	var keys := _tags.keys()
	for key in keys:
		if not specs.any(func(spec: Dictionary) -> bool: return spec.key == key):
			_tags[key].queue_free()
			_tags.erase(key)


func _queue_camera() -> void:
	if _camera_pending:
		return
	_camera_pending = true
	_update_camera.call_deferred()


func _update_camera() -> void:
	_camera_pending = false
	var look := Vector3(-.25, .9, -.23)
	if _snapshot.get("look") is Dictionary:
		var spot: Dictionary = _snapshot.look
		look = Vector3(float(spot.get("x", look.x)), 1.05, float(spot.get("z", look.z)))
	var view_size := float(_snapshot.get("view_size", -1.0))
	room.arrange_camera(_camera_yaw, _camera_pitch, _camera_zoom, viewport.size, look, view_size)
	_refresh_status()
	_refresh_tags()


func _mouse_floor(at: Vector2) -> void:
	var within := at * Vector2(viewport.size) / size.max(Vector2.ONE)
	var floor: Variant = room.floor_at(within)
	if floor is Vector2:
		_ensure_preview()
		_preview_at = floor
		_draw_preview()


func _picked_figure(at: Vector2) -> String:
	var scale_factor := size / Vector2(viewport.size).max(Vector2.ONE)
	var closest := ""
	var best := INF
	for id in _figures:
		var i: int = _figure_slots[id]
		var actor: Node3D = room.people[i].root
		var head: Node3D = room.people[i].head
		var h := room.camera.unproject_position(head.global_position) * scale_factor
		var foot := room.camera.unproject_position(actor.global_position) * scale_factor
		var half := clampf((foot - h).length() * .24, 9.0, 33.0)
		var hit := Rect2(h - Vector2(half, half), Vector2(half * 2.0, half * 2.0))
		hit = hit.expand(foot + Vector2(half * .7, 0.0)).expand(foot - Vector2(half * .7, 0.0))
		var tag := _tags.get("actor/" + id) as PanelContainer
		if hit.has_point(at) or (tag != null and tag.visible and tag.get_rect().has_point(at)):
			var distance := ((h + foot) * .5).distance_squared_to(at)
			if distance < best:
				closest = id
				best = distance
	return closest


func _ensure_preview() -> void:
	if _previewing:
		return
	var data: Dictionary = _figures[_selected_id]
	_preview_at = data.at
	_preview_yaw = data.yaw
	_previewing = true


func _draw_preview() -> void:
	var reason := placement_error(_preview_at.x, _preview_at.y)
	room.show_preview(_preview_at, _preview_yaw, reason.is_empty())
	_refresh_status()
	_refresh_tags()


func _reset_preview() -> void:
	_previewing = false
	_floor_drag = false
	room.hide_preview()


func _cancel_preview() -> void:
	if not _previewing:
		return
	_reset_preview()
	_notice = "Постановка отменена."
	_refresh_status()
	_refresh_tags()


func _confirm_preview() -> void:
	if not _previewing or not _can_place() or not _is_placeable(_selected_id):
		return
	var problem := placement_error(_preview_at.x, _preview_at.y)
	if not problem.is_empty():
		placement_attempt_rejected.emit(_preview_at.x, _preview_at.y, _preview_yaw, problem)
		placement_rejected.emit(problem)
		return
	var at := _preview_at
	var yaw := _preview_yaw
	_reset_preview()
	_notice = "Положение передано."
	_refresh_status()
	_refresh_tags()
	placement_requested.emit(at.x, at.y, yaw)


func _select_figure(id: String) -> void:
	_reset_preview()
	_selected_id = id
	_notice = "" if _can_place() and _is_placeable(id) else str(_figures[id].label)
	_refresh_selection()
	_refresh_status()
	_refresh_tags()
	figure_selected.emit(id)


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		if event.button_index in [MOUSE_BUTTON_RIGHT, MOUSE_BUTTON_MIDDLE]:
			_orbit_drag = event.pressed
			accept_event()
		elif event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
			var factor := 1.09 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 1.0 / 1.09
			set_camera(_camera_yaw, _camera_pitch, _camera_zoom * factor)
			camera_changed.emit(_camera_yaw, _camera_pitch, _camera_zoom)
			accept_event()
		elif event.button_index == MOUSE_BUTTON_LEFT and not _is_locked():
			if not event.pressed:
				_floor_drag = false
				return
			grab_focus()
			var picked := _picked_figure(event.position)
			if not picked.is_empty():
				_select_figure(picked)
			elif _can_place() and _is_placeable(_selected_id):
				_floor_drag = true
				_mouse_floor(event.position)
			accept_event()
	elif event is InputEventMouseMotion:
		if _orbit_drag:
			set_camera(_camera_yaw - event.relative.x * .008, _camera_pitch + event.relative.y * .006, _camera_zoom)
			camera_changed.emit(_camera_yaw, _camera_pitch, _camera_zoom)
			accept_event()
		elif _floor_drag and _can_place() and _is_placeable(_selected_id):
			_mouse_floor(event.position)
			accept_event()
	elif event is InputEventKey and event.pressed and not _is_locked():
		var key: int = event.physical_keycode if event.physical_keycode != KEY_NONE else event.keycode
		var slot := [KEY_1, KEY_2, KEY_3].find(key)
		if slot < 0:
			slot = [KEY_KP_1, KEY_KP_2, KEY_KP_3].find(event.keycode)
		if slot >= 0 and slot < _figures.size() and not event.echo:
			_select_figure(_figures.keys()[slot])
			accept_event()
		elif _can_place() and _is_placeable(_selected_id):
			_key_input(event)


func _key_input(event: InputEventKey) -> void:
	var units := MOVE_STEP / 3.0 if event.shift_pressed else MOVE_STEP
	var turn := TURN_STEP / 3.0 if event.shift_pressed else TURN_STEP
	var move := Vector2.ZERO
	var rotate_by := 0.0
	match event.physical_keycode if event.physical_keycode != KEY_NONE else event.keycode:
		KEY_LEFT, KEY_A: move.x = -units
		KEY_RIGHT, KEY_D: move.x = units
		KEY_UP, KEY_W: move.y = -units
		KEY_DOWN, KEY_S: move.y = units
		KEY_Q: rotate_by = -turn
		KEY_E: rotate_by = turn
		KEY_ESCAPE:
			if _previewing:
				_cancel_preview()
				accept_event()
			return
		KEY_ENTER, KEY_KP_ENTER:
			if _previewing and not event.echo:
				_confirm_preview()
				accept_event()
			return
		_: return
	_ensure_preview()
	_preview_at += move
	_preview_yaw = _degrees(_preview_yaw + rotate_by)
	_draw_preview()
	accept_event()
