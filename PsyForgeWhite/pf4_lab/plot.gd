extends Control

signal picked(step: int)

const COLORS := {"C": Color("#68768c"), "A": Color("#2854ca"), "B": Color("#a83e37"), "P": Color("#2854ca")}
var series: Dictionary = {}
var ticks: Array = []
var selected := -1
var hovered := -1
var scale_percent := true
var inline_legend := false


func _ready() -> void:
	custom_minimum_size.y = 152
	mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	mouse_exited.connect(func():
		hovered = -1
		queue_redraw())


func show_series(points: Dictionary, labels: Array, current: int, percent := true) -> void:
	series = points
	ticks = labels
	selected = current
	scale_percent = percent
	queue_redraw()


func _bounds() -> Rect2:
	return Rect2(40, 13, maxf(1, size.x - 56), maxf(1, size.y - 46))


func _x(i: int) -> float:
	var r := _bounds()
	return r.position.x + r.size.x * float(i) / float(maxi(1, ticks.size() - 1))


func _gui_input(event: InputEvent) -> void:
	if not scale_percent or ticks.is_empty():
		return
	var r := _bounds()
	if event is InputEventMouseMotion:
		var nearest := clampi(roundi((event.position.x - r.position.x) / r.size.x * (ticks.size() - 1)), 0, ticks.size() - 1)
		hovered = nearest if r.grow(10).has_point(event.position) else -1
		tooltip_text = "Перейти к шагу %s" % str(ticks[hovered]) if hovered >= 0 else ""
		queue_redraw()
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		if r.grow(10).has_point(event.position):
			var i := roundi((event.position.x - r.position.x) / r.size.x * (ticks.size() - 1))
			picked.emit(clampi(i, 0, ticks.size() - 1))
			accept_event()


func _draw() -> void:
	var r := _bounds()
	var font := ThemeDB.fallback_font
	var ink := Color("#506078")
	var lo := 0.0
	var hi := 1.0
	var drawn := false
	if not scale_percent:
		lo = INF
		hi = -INF
		for points in series.values():
			for point in points:
				if point != null:
					lo = minf(lo, float(point))
					hi = maxf(hi, float(point))
		if lo == INF:
			lo = 0.0
			hi = 1.0
		hi = maxf(lo + 0.01, hi)
	if selected >= 0 and selected < ticks.size():
		draw_rect(Rect2(_x(selected) - 5, r.position.y, 10, r.size.y), Color("#e0e9fb"))
	if hovered >= 0 and hovered < ticks.size() and hovered != selected:
		var x := _x(hovered)
		draw_line(Vector2(x, r.position.y), Vector2(x, r.end.y), Color("#a5b8dc"))
	for i in range(3):
		var y := r.end.y - i * r.size.y / 2.0
		draw_line(Vector2(r.position.x, y), Vector2(r.end.x, y), Color("#dce3ed"))
		var value := lerpf(lo, hi, i / 2.0)
		draw_string(font, Vector2(1, y + 4), "%d%%" % roundi(value * 100) if scale_percent else "%.2f" % value, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, ink)
	for id in series:
		var previous := Vector2.INF
		var col: Color = COLORS.get(id, ink)
		var points: Array = series[id]
		for i in range(mini(points.size(), ticks.size())):
			var point: Variant = points[i]
			if point == null:
				previous = Vector2.INF
				continue
			drawn = true
			var position := Vector2(_x(i), r.end.y - (float(point) - lo) / (hi - lo) * r.size.y)
			if scale_percent and previous != Vector2.INF:
				draw_line(previous, position, col, 1.8, true)
			draw_circle(position, 3.6 if id != "C" else 4.7, col, id != "C", 1.5 if id == "C" else -1.0, true)
			previous = position
	var skip := 1
	if scale_percent and ticks.size() > 1:
		var label_width := font.get_string_size(str(ticks.back()), HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x
		skip = maxi(1, ceili((label_width + 3.0) * (ticks.size() - 1) / r.size.x))
	for i in range(ticks.size()):
		if i % skip == 0 or i == selected:
			var text := str(ticks[i])
			var width := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x
			var x := clampf(_x(i) - width * 0.5, 0, maxf(0, size.x - width - 2))
			draw_string(font, Vector2(x, r.end.y + 21), text, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color("#2352af") if i == selected else ink)
	if not drawn and scale_percent:
		draw_string(font, Vector2(r.position.x, r.get_center().y - 6), "Нет полной тройки", HORIZONTAL_ALIGNMENT_CENTER, r.size.x, 13, ink)
	if inline_legend:
		var x := r.end.x
		for id in ["B", "A", "C"]:
			if not series.has(id):
				continue
			var width := font.get_string_size(id, HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x
			x -= width
			draw_string(font, Vector2(x, 10), id, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, COLORS[id])
			draw_line(Vector2(x - 15, 6), Vector2(x - 4, 6), COLORS[id], 2.0, true)
			x -= 25
