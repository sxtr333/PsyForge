extends Control
## One screen: the field, then the same situation in two copies.

const STAGE := preload("res://pf6/stage.gd")

var _request: Label
var _stage: Control
var _left_title: Label
var _left_say: Label
var _left_note: Label
var _right_title: Label
var _right_say: Label
var _right_note: Label
var _situation: Label


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var column := VBoxContainer.new()
	column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	column.add_theme_constant_override("separation", 12)
	add_child(column)

	_request = _label(22, Color("#142e2c"))
	_request.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_request)

	var body := HBoxContainer.new()
	body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	body.add_theme_constant_override("separation", 16)
	column.add_child(body)

	_stage = STAGE.new()
	_stage.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_stage.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_stage.custom_minimum_size = Vector2(640, 480)
	body.add_child(_stage)

	var side := VBoxContainer.new()
	side.custom_minimum_size = Vector2(420, 0)
	side.size_flags_vertical = Control.SIZE_EXPAND_FILL
	side.add_theme_constant_override("separation", 12)
	body.add_child(side)

	_situation = _label(16, Color("#1f5c54"))
	_situation.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	side.add_child(_situation)
	var left_card := _card("Был на расстановке")
	side.add_child(left_card)
	var left_box := left_card.get_child(0)
	_left_title = left_box.get_child(0)
	_left_say = left_box.get_child(1)
	_left_note = left_box.get_child(2)
	var right_card := _card("Не был")
	side.add_child(right_card)
	var right_box := right_card.get_child(0)
	_right_title = right_box.get_child(0)
	_right_say = right_box.get_child(1)
	_right_note = right_box.get_child(2)


func open_board(boot: Dictionary) -> void:
	var focus: Dictionary = boot.get("focus_branch", {})
	var lives: Dictionary = boot.get("lives", {})
	var request := str(focus.get("request", lives.get("request", "")))
	_request.text = request
	_situation.text = "Потом одна и та же ситуация: " + str(lives.get("situation", ""))
	var branches: Array = lives.get("branches", [])
	_fill(_left_title, _left_say, _left_note, branches[0] if branches.size() > 0 else {})
	_fill(_right_title, _right_say, _right_note, branches[1] if branches.size() > 1 else {})
	_show_field(focus)


func _show_field(focus: Dictionary) -> void:
	if not _stage.has_method("set_request"):
		return
	_stage.set_request("Поле")
	_stage.reset_branch("S")
	var events: Array = focus.get("events", [])
	for event in events:
		if typeof(event) != TYPE_DICTIONARY:
			continue
		_stage.apply_event(event, "S", false)


func _fill(title: Label, say: Label, note: Label, branch: Dictionary) -> void:
	var client: Dictionary = branch.get("client", {})
	title.text = str(branch.get("title", ""))
	say.text = "«%s»" % str(client.get("line", ""))
	note.text = str(client.get("consequence", ""))


func _card(heading: String) -> PanelContainer:
	var panel := PanelContainer.new()
	panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
	panel.add_theme_stylebox_override("panel", _paper())
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 8)
	panel.add_child(column)
	var head := _label(13, Color("#1f5c54"))
	head.text = heading
	column.add_child(head)
	var say := _label(20, Color("#142e2c"))
	say.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(say)
	var note := _label(15, Color("#4b6460"))
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(note)
	return panel


func _paper() -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = Color("#f7faf8")
	box.border_color = Color("#c5d4cf")
	box.set_border_width_all(1)
	box.set_corner_radius_all(12)
	box.set_content_margin_all(16)
	return box


func _label(size: int, color: Color) -> Label:
	var label := Label.new()
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", color)
	return label
