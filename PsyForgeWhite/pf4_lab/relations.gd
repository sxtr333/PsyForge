extends Control

signal picked(index: int)

var nodes: Array = []
var edges: Array = []
var selected := -1
var centers: Dictionary = {}


func _ready() -> void:
	custom_minimum_size.y = 174
	tooltip_text = "Щёлкни по стрелке или выбери связь в списке"
	mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND


func _line(index: int) -> PackedVector2Array:
	var edge: Array = edges[index]
	var a: Vector2 = centers.get(edge[0], Vector2.ZERO)
	var b: Vector2 = centers.get(edge[1], Vector2.ZERO)
	var direction := (b - a).normalized()
	var offset := direction.orthogonal() * 4
	var inset := minf(53, a.distance_to(b) * 0.31)
	return PackedVector2Array([a + direction * inset + offset, b - direction * inset + offset])


func _draw() -> void:
	if nodes.is_empty():
		return
	var font := ThemeDB.fallback_font
	var card := StyleBoxFlat.new()
	card.bg_color = Color("#f0f5ff")
	card.set_corner_radius_all(7)
	draw_style_box(card, Rect2(Vector2.ZERO, size))
	var mid := size / 2.0
	var anchors := [Vector2(0.5, 0.5), Vector2(0.20, 0.20), Vector2(0.80, 0.20),
		Vector2(0.80, 0.80), Vector2(0.20, 0.80), Vector2(0.5, 0.12)]
	for i in range(mini(anchors.size(), nodes.size())):
		centers[nodes[i][0]] = anchors[i] * size
	for i in range(edges.size()):
		var line := _line(i)
		var d := (line[1] - line[0]).normalized()
		var col := Color("#2558ae") if i == selected else Color("#8296b4")
		draw_line(line[0], line[1], col, 2.5 if i == selected else 1.4, true)
		draw_colored_polygon(PackedVector2Array([line[1] + d * 3, line[1] - d * 7 + d.orthogonal() * 4,
			line[1] - d * 7 - d.orthogonal() * 4]), col)
	for i in range(mini(anchors.size(), nodes.size())):
		var node: Array = nodes[i]
		var name_text := str(node[1])
		var pos: Vector2 = centers.get(node[0], mid)
		var width := minf(size.x * (0.48 if i == 5 else 0.37), font.get_string_size(name_text, HORIZONTAL_ALIGNMENT_LEFT, -1, 13).x + 14)
		var bounds := Rect2(pos - Vector2(width * 0.5, 12), Vector2(width, 24))
		draw_rect(bounds, Color("#2352af") if i == 0 else Color.WHITE)
		draw_rect(bounds, Color("#afc3df"), false)
		var fs := 13
		while fs > 10 and font.get_string_size(name_text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width - 4:
			fs -= 1
		draw_string(font, Vector2(bounds.position.x, pos.y + 5), name_text, HORIZONTAL_ALIGNMENT_CENTER, width, fs,
			Color.WHITE if i == 0 else Color("#172639"))


func _gui_input(event: InputEvent) -> void:
	if not event is InputEventMouseButton or event.button_index != MOUSE_BUTTON_LEFT or not event.pressed:
		return
	var distance := 13.0
	var hit := -1
	for i in range(edges.size()):
		var line := _line(i)
		var nearest := Geometry2D.get_closest_point_to_segment(event.position, line[0], line[1])
		var gap := nearest.distance_to(event.position)
		if gap < distance:
			distance = gap
			hit = i
	if hit >= 0:
		picked.emit(hit)
		accept_event()
