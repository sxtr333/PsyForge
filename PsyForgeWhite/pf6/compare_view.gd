extends Control
## PF6 dual-room compare UI. Loads pf6.compare/1 bundles; host supplies room snapshots.

signal marker_selected(sync_key: Array, left_event_id: int, right_event_id: int, marker: String)
signal bundle_loaded(bundle: Dictionary)
signal pair_changed(left_arm: String, right_arm: String)
signal exited

const SCHEMA := "pf6.compare/1"
const MARKER_COLORS := {
	"same": Color("2d6a4f"),
	"words_diverged": Color("e09f3e"),
	"actions_diverged_outside": Color("c1121f"),
	"actions_diverged_meeting": Color("9d0208"),
	"incomplete": Color("6c757d"),
}

var _bundle: Dictionary = {}
var _marker_buttons: Array[Button] = []


func _ready() -> void:
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	if get_child_count() == 0:
		_build_shell()


func _build_shell() -> void:
	var root := VBoxContainer.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.add_theme_constant_override("separation", 8)
	add_child(root)

	var header := HBoxContainer.new()
	root.add_child(header)
	var title := Label.new()
	title.name = "Title"
	title.text = "Сравнение · выберите пару"
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header.add_child(title)
	var status := Label.new()
	status.name = "Status"
	status.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	header.add_child(status)

	var rooms := HBoxContainer.new()
	rooms.size_flags_vertical = Control.SIZE_EXPAND_FILL
	rooms.add_theme_constant_override("separation", 10)
	root.add_child(rooms)

	for side in ["LeftRoom", "RightRoom"]:
		var col := VBoxContainer.new()
		col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		col.size_flags_stretch_ratio = 1.0
		rooms.add_child(col)
		var cap := Label.new()
		cap.name = "%sCaption" % side
		cap.text = side
		col.add_child(cap)
		var slot := PanelContainer.new()
		slot.name = side
		slot.custom_minimum_size = Vector2(280, 220)
		slot.size_flags_vertical = Control.SIZE_EXPAND_FILL
		col.add_child(slot)

	var summary := RichTextLabel.new()
	summary.name = "Summary"
	summary.fit_content = true
	summary.scroll_active = false
	summary.bbcode_enabled = true
	root.add_child(summary)

	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0, 72)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	root.add_child(scroll)
	var markers := HBoxContainer.new()
	markers.name = "Markers"
	markers.add_theme_constant_override("separation", 4)
	scroll.add_child(markers)


func open_pair(home_bundle: Dictionary, seed: int, left_arm: String, right_arm: String) -> void:
	## Host (lab_main) entry: build compare from study records already in memory.
	var left: Dictionary = {}
	var right: Dictionary = {}
	for record in home_bundle.get("records", []):
		if typeof(record) != TYPE_DICTIONARY:
			continue
		if int(record.get("seed", -1)) == seed and str(record.get("arm")) == left_arm:
			left = record
		if int(record.get("seed", -1)) == seed and str(record.get("arm")) == right_arm:
			right = record
	var pair := "%s−%s" % [left_arm, right_arm]
	var timeline: Array = []
	var markers: Array = []
	# Lightweight client-side align by wave+action+probe (full sync lives in Python compare.py).
	var left_events: Array = left.get("events", [])
	var right_events: Array = right.get("events", [])
	var n := mini(left_events.size(), right_events.size())
	var first_div: Dictionary = {}
	for i in range(n):
		var le: Dictionary = left_events[i]
		var re: Dictionary = right_events[i]
		var kind := "same"
		if str(le.get("action")) != str(re.get("action")):
			kind = "actions_diverged_meeting"
		elif str(le.get("line")) != str(re.get("line")):
			kind = "words_diverged"
		var row := {
			"sync_key": ["wave", le.get("wave"), le.get("action"), i],
			"marker": kind,
			"left": le,
			"right": re,
		}
		timeline.append(row)
		markers.append(kind)
		if kind != "same" and first_div.is_empty():
			first_div = {"kind": kind, "sync_key": row["sync_key"], "left": le, "right": re}
	load_bundle({
		"schema": SCHEMA,
		"seed": seed,
		"pair": pair,
		"left_arm": left_arm,
		"right_arm": right_arm,
		"timeline": timeline,
		"markers": markers,
		"first_divergence": first_div,
		"return_to_same_action": {},
		"incomplete_pairs": [],
		"no_difference": first_div.is_empty() and n > 0,
	})
	if find_child("Title", true, false) == null:
		_build_shell()
	var back := Button.new()
	back.text = "← К исследованию"
	back.pressed.connect(func() -> void: exited.emit())
	add_child(back)


func load_bundle(bundle: Dictionary) -> void:
	if str(bundle.get("schema", "")) != SCHEMA:
		push_warning("compare_view: unexpected schema %s" % str(bundle.get("schema")))
	_bundle = bundle
	if find_child("Title", true, false) == null:
		_build_shell()
	_refresh()
	bundle_loaded.emit(bundle)


func load_json(path: String) -> Error:
	var text := FileAccess.get_file_as_string(path)
	if text.is_empty():
		return ERR_FILE_NOT_FOUND
	var data: Variant = JSON.parse_string(text)
	if typeof(data) != TYPE_DICTIONARY:
		return ERR_PARSE_ERROR
	load_bundle(data)
	return OK


func get_bundle() -> Dictionary:
	return _bundle


func clear_rooms() -> void:
	for slot_name in ["LeftRoom", "RightRoom"]:
		var slot: PanelContainer = find_child(slot_name, true, false) as PanelContainer
		if slot:
			for child in slot.get_children():
				child.queue_free()


func _refresh() -> void:
	_clear_markers()
	var title: Label = find_child("Title", true, false) as Label
	var status: Label = find_child("Status", true, false) as Label
	var summary: RichTextLabel = find_child("Summary", true, false) as RichTextLabel
	if title:
		title.text = "№ %s · %s" % [_bundle.get("seed", "?"), _bundle.get("pair", "?")]
	if status:
		if _bundle.get("no_difference", false):
			status.text = "Различий нет"
		elif not _bundle.get("incomplete_pairs", []).is_empty():
			status.text = "Есть неполные пары"
		else:
			status.text = "Есть расхождения"
	pair_changed.emit(str(_bundle.get("left_arm", "")), str(_bundle.get("right_arm", "")))
	if summary:
		summary.text = _summary_bbcode()
	_set_captions()
	_build_markers()


func _set_captions() -> void:
	for side, arm_key in [["LeftRoomCaption", "left_arm"], ["RightRoomCaption", "right_arm"]]:
		var cap: Label = find_child(side, true, false) as Label
		if cap:
			cap.text = str(_bundle.get(arm_key, "?"))


func _summary_bbcode() -> String:
	var lines: PackedStringArray = []
	if _bundle.get("no_difference", false):
		lines.append("[color=#2d6a4f]На всех полных точках синхронизации различий нет.[/color]")
	var first: Variant = _bundle.get("first_divergence")
	if first is Dictionary and not first.is_empty():
		lines.append(
			"Первое расхождение: [b]%s[/b] · T%s" % [
				str(first.get("kind", "")),
				_fmt_sync(first.get("sync_key", [])),
			]
		)
	var ret: Variant = _bundle.get("return_to_same_action")
	if ret is Dictionary and not ret.is_empty():
		lines.append(
			"Вернулись к одинаковому действию «%s» на T%s" % [
				str(ret.get("action", "")),
				_fmt_sync(ret.get("sync_key", [])),
			]
		)
	var inc: Array = _bundle.get("incomplete_pairs", [])
	if not inc.is_empty():
		lines.append("[color=#6c757d]Неполных пар: %d (null, без достройки).[/color]" % inc.size())
	return "\n".join(lines)


func _fmt_sync(key: Variant) -> String:
	if typeof(key) != TYPE_ARRAY or key.is_empty():
		return "?"
	if key.size() >= 4:
		return "%s/%s#%s" % [key[1], key[2], key[3]]
	return "%s/%s" % [key[1], key[2]]


func _clear_markers() -> void:
	for btn in _marker_buttons:
		if is_instance_valid(btn):
			btn.queue_free()
	_marker_buttons.clear()


func _build_markers() -> void:
	var row: HBoxContainer = find_child("Markers", true, false) as HBoxContainer
	if row == null:
		return
	var timeline: Array = _bundle.get("timeline", [])
	for i in range(timeline.size()):
		var row_data: Dictionary = timeline[i]
		var btn := Button.new()
		btn.focus_mode = Control.FOCUS_ALL
		btn.custom_minimum_size = Vector2(28, 28)
		btn.tooltip_text = "%s · %s" % [row_data.get("marker", ""), _fmt_sync(row_data.get("sync_key"))]
		var kind := str(row_data.get("marker", "incomplete"))
		var col: Color = MARKER_COLORS.get(kind, Color.GRAY)
		btn.add_theme_color_override("font_color", col)
		btn.text = str(i + 1)
		var sync_key: Array = row_data.get("sync_key", [])
		var left_id := int((row_data.get("left") as Dictionary).get("id", -1)) if row_data.get("left") else -1
		var right_id := int((row_data.get("right") as Dictionary).get("id", -1)) if row_data.get("right") else -1
		btn.pressed.connect(func() -> void:
			marker_selected.emit(sync_key, left_id, right_id, kind)
		)
		row.add_child(btn)
		_marker_buttons.append(btn)