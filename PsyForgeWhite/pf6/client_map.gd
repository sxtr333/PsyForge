extends Control
## Pan the client map. Step along the mastery branch. No choices for the client.

signal field_requested

const INK := Color("#142e2c")
const PINE := Color("#1f5c54")
const PAPER := Color("#f4f7f5")
const MASTERY := Color("#1f5c54")
const ORIGIN := Color("#3d4c6a")

var _map: Dictionary = {}
var _nodes: Dictionary = {}
var _order: Array[String] = []
var _index := 0
var _canvas: Control
var _detail_title: Label
var _detail_body: Label
var _branch_label: Label
var _drag := false
var _drag_from := Vector2.ZERO
var _canvas_from := Vector2.ZERO


func _ready() -> void:
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	custom_minimum_size = Vector2(0, 420)
	_build()


func open_map(data: Dictionary) -> void:
	_map = data
	_order.clear()
	for branch in data.get("branches", []):
		if str(branch.get("id")) != "mastery":
			continue
		for node_id in branch.get("node_ids", []):
			_order.append(str(node_id))
	_clear_canvas()
	_draw_edges()
	_draw_nodes()
	_index = 0
	if not _order.is_empty():
		_select(_order[0])
	_canvas.position = Vector2(12, 8)


func _build() -> void:
	var column := VBoxContainer.new()
	column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	column.add_theme_constant_override("separation", 8)
	add_child(column)

	var bar := HBoxContainer.new()
	bar.add_theme_constant_override("separation", 8)
	column.add_child(bar)
	_branch_label = Label.new()
	_branch_label.text = "Ветка освоения"
	_branch_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bar.add_child(_branch_label)
	bar.add_child(_step_button("← Назад по ветке", -1))
	bar.add_child(_step_button("Дальше по ветке →", 1))

	var split := HBoxContainer.new()
	split.size_flags_vertical = Control.SIZE_EXPAND_FILL
	split.add_theme_constant_override("separation", 10)
	column.add_child(split)

	var viewport := Control.new()
	viewport.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	viewport.size_flags_vertical = Control.SIZE_EXPAND_FILL
	viewport.clip_contents = true
	viewport.gui_input.connect(_on_map_input)
	split.add_child(viewport)

	_canvas = Control.new()
	_canvas.custom_minimum_size = Vector2(980, 1280)
	_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	viewport.add_child(_canvas)

	var detail := PanelContainer.new()
	detail.custom_minimum_size = Vector2(300, 0)
	split.add_child(detail)
	var text_col := VBoxContainer.new()
	detail.add_child(text_col)
	_detail_title = Label.new()
	_detail_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_detail_title.add_theme_font_size_override("font_size", 18)
	text_col.add_child(_detail_title)
	_detail_body = Label.new()
	_detail_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_detail_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	text_col.add_child(_detail_body)
	var open_field := Button.new()
	open_field.text = "Смотреть это на поле"
	open_field.pressed.connect(func() -> void: field_requested.emit())
	text_col.add_child(open_field)


func _step_button(text: String, delta: int) -> Button:
	var button := Button.new()
	button.text = text
	button.pressed.connect(_step.bind(delta))
	return button


func _step(delta: int) -> void:
	if _order.is_empty():
		return
	_index = clampi(_index + delta, 0, _order.size() - 1)
	_select(_order[_index])
	_center_on(_order[_index])


func _clear_canvas() -> void:
	for child in _canvas.get_children():
		child.queue_free()
	_nodes.clear()


func _draw_edges() -> void:
	for edge in _map.get("edges", []):
		if typeof(edge) != TYPE_ARRAY or edge.size() < 2:
			continue
		var a: Vector2 = _anchor(str(edge[0]))
		var b: Vector2 = _anchor(str(edge[1]))
		if a == Vector2.ZERO or b == Vector2.ZERO:
			continue
		var line := Line2D.new()
		line.width = 2.0
		line.default_color = Color("#9aada8")
		line.points = PackedVector2Array([a, b])
		line.z_index = 0
		_canvas.add_child(line)


func _anchor(node_id: String) -> Vector2:
	for node in _map.get("nodes", []):
		if str(node.get("id")) == node_id:
			return Vector2(float(node.get("x", 0)) + 120, float(node.get("y", 0)) + 28)
	return Vector2.ZERO


func _draw_nodes() -> void:
	for node in _map.get("nodes", []):
		if typeof(node) != TYPE_DICTIONARY:
			continue
		var button := Button.new()
		button.text = str(node.get("title", ""))
		button.position = Vector2(float(node.get("x", 0)), float(node.get("y", 0)))
		button.custom_minimum_size = Vector2(240, 56)
		button.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		var branch := str(node.get("branch", ""))
		var color := PINE if branch == "mastery" or branch == "request" else ORIGIN
		button.add_theme_color_override("font_color", color)
		var node_id := str(node.get("id"))
		button.pressed.connect(_select.bind(node_id))
		_canvas.add_child(button)
		_nodes[node_id] = button


func _select(node_id: String) -> void:
	var node := _find(node_id)
	if node.is_empty():
		return
	var at := _order.find(node_id)
	if at >= 0:
		_index = at
	_branch_label.text = "Ветка освоения · %d / %d" % [_index + 1, _order.size()] if at >= 0 else "Откуда"
	_detail_title.text = str(node.get("title", ""))
	var lines: PackedStringArray = []
	lines.append(str(node.get("does", "")))
	lines.append("")
	lines.append("Осваивает: " + str(node.get("learns", "")))
	lines.append("Как: " + str(node.get("how", "")))
	for source in node.get("cards", []):
		if typeof(source) != TYPE_DICTIONARY:
			continue
		lines.append("")
		lines.append("%s · %s · %s" % [source.get("id"), source.get("kind"), source.get("period")])
		lines.append(str(source.get("text", "")))
	_detail_body.text = "\n".join(lines)
	for id in _nodes:
		var button: Button = _nodes[id]
		button.modulate = Color.WHITE if id != node_id else Color(0.85, 0.95, 0.9)


func _find(node_id: String) -> Dictionary:
	for node in _map.get("nodes", []):
		if typeof(node) == TYPE_DICTIONARY and str(node.get("id")) == node_id:
			return node
	return {}


func _center_on(node_id: String) -> void:
	if not _nodes.has(node_id):
		return
	var button: Button = _nodes[node_id]
	var viewport := _canvas.get_parent() as Control
	if viewport == null:
		return
	_canvas.position = viewport.size * 0.35 - button.position


func _on_map_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		_drag = event.pressed
		_drag_from = event.position
		_canvas_from = _canvas.position
	elif event is InputEventMouseMotion and _drag:
		_canvas.position = _canvas_from + event.position - _drag_from
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_WHEEL_UP:
		_canvas.scale = (_canvas.scale * 1.08).clamp(Vector2(0.7, 0.7), Vector2(1.6, 1.6))
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
		_canvas.scale = (_canvas.scale * 0.92).clamp(Vector2(0.7, 0.7), Vector2(1.6, 1.6))
