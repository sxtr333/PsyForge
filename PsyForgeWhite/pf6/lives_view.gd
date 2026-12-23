extends Control
## Two lives after one start. The outside sentence is the same.

signal closed

var _title: Label
var _situation: Label
var _left: Label
var _right: Label


func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var column := VBoxContainer.new()
	column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	column.add_theme_constant_override("separation", 10)
	add_child(column)
	column.add_child(_button("← К карте", func() -> void: closed.emit()))
	_title = _line(20)
	column.add_child(_title)
	_situation = _line(16)
	_situation.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_situation)
	var row := HBoxContainer.new()
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 16)
	column.add_child(row)
	_left = _column(row)
	_right = _column(row)


func open_lives(data: Dictionary) -> void:
	_title.text = "Одно событие после. Две копии. Чужая память не передаётся."
	_situation.text = str(data.get("situation", ""))
	var branches: Array = data.get("branches", [])
	_left.text = _text(branches[0] if branches.size() > 0 else {})
	_right.text = _text(branches[1] if branches.size() > 1 else {})


func _text(branch: Dictionary) -> String:
	if branch.is_empty():
		return ""
	var client: Dictionary = branch.get("client", {})
	var lines: PackedStringArray = []
	lines.append(str(branch.get("title", "")))
	lines.append("")
	lines.append("Восприятие: " + str(client.get("perception", "")))
	var memory: Array = client.get("memory", [])
	lines.append("Память:")
	for item in memory:
		lines.append("· " + str(item))
	lines.append("Чувство: " + str(client.get("feel", "")))
	var conflict = client.get("conflict")
	lines.append("Конфликт: " + (str(conflict) if conflict != null else "нет"))
	lines.append("Поступок: " + str(client.get("action", "")))
	lines.append(str(client.get("line", "")))
	lines.append("Последствие: " + str(client.get("consequence", "")))
	return "\n".join(lines)


func _column(parent: Node) -> Label:
	var label := _line(15)
	label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	label.size_flags_vertical = Control.SIZE_EXPAND_FILL
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	parent.add_child(label)
	return label


func _line(size: int) -> Label:
	var label := Label.new()
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", Color("#142e2c"))
	return label


func _button(text: String, cb: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.pressed.connect(cb)
	return button
