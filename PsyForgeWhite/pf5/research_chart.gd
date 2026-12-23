extends Control
## Native chart. A mark moves the read-only 3D scene to a committed snapshot.

signal point_requested(event: Variant)

const INK := Color("#23413b")
const QUIET := Color("#526a63")
const RULE := Color("#cbd8ce")
const SELECTION := Color("#185b50")
const LANES := ["Встреча", "Постановка", "Жизнь", "Последствия", "Память"]
const COLORS := [Color("#31626c"), Color("#685287"), Color("#3d6c43"), Color("#af5a31"), Color("#3f537c")]
const MEETING := Color("#205952")
const LIFE := Color("#af5a31")
const MISSING := Color("#8a9a94")
const _MEETING_KINDS := ["close", "entry", "opening", "finish"]

var points: Array = []
var metric := ""
var selected := -1
var hover := -1
var chart_top := 0.0
var chart_bottom := 0.0
var axis_left := 0.0
var axis_width := 0.0


func _ready() -> void:
	custom_minimum_size.y = 191.0
	size_flags_horizontal = SIZE_EXPAND_FILL
	focus_mode = FOCUS_ALL
	mouse_default_cursor_shape = CURSOR_POINTING_HAND
	mouse_exited.connect(func() -> void:
		hover = -1
		queue_redraw())
	focus_entered.connect(queue_redraw)
	focus_exited.connect(queue_redraw)


func configure(projection: Dictionary, measure_id: String, current_focus: String) -> void:
	points = projection.get("points", [])
	metric = measure_id
	selected = -1
	for index in range(points.size()):
		if str(points[index].get("event", "")) == current_focus or (index == 0 and current_focus == "T0"):
			selected = index
			break
	queue_redraw()


func _x(index: int) -> float:
	return axis_left + axis_width * float(index) / float(maxi(points.size() - 1, 1))


func _flags(point: Dictionary) -> PackedStringArray:
	var tags: PackedStringArray = []
	if not point.get("reversals", []).is_empty():
		tags.append("разворот")
	var kind := str(point.get("kind", ""))
	var phase := str(point.get("phase", ""))
	if kind in _MEETING_KINDS:
		tags.append("встреча")
	if phase in ["W2", "W4"]:
		tags.append("жизнь")
	var score: Dictionary = point.get("measures", {}).get(metric, {})
	if score.is_empty() or int(score.get("N", 0)) == 0:
		tags.append("нет данных")
	return tags


func _lane(point: Dictionary) -> int:
	var kind := str(point.get("kind", ""))
	var phase := str(point.get("phase", ""))
	if kind in ["recall", "memory_consent"]:
		return 4
	if kind in ["receipt", "undelivered", "request_received", "request_undelivered", "talk_held"]:
		return 3
	if phase in ["W2", "W4", "W5"]:
		return 2
	if kind.begins_with("placement") or kind in ["nomination", "role_accepted", "space_decision",
			"observation", "role_release", "observation_evaluation", "release"]:
		return 1
	return 0


func _draw() -> void:
	if points.is_empty():
		return
	var font := get_theme_default_font()
	var canvas_width := size.x
	draw_rect(Rect2(Vector2.ZERO, size), Color("#f0f5f0"))
	axis_left = 89.0
	axis_width = maxf(canvas_width - axis_left - 16.0, 7.0)
	chart_top = 124.0
	chart_bottom = size.y - 17.0
	var density := maxi(1, ceili(points.size() / maxf(2.0, axis_width / 25.0)))
	for i in range(LANES.size()):
		var y := 16.0 + 17.0 * i
		draw_string(font, Vector2(8, y + 4), LANES[i], HORIZONTAL_ALIGNMENT_LEFT, -1, 11, QUIET)
		draw_line(Vector2(axis_left, y), Vector2(axis_left + axis_width, y), RULE)
	for idx in range(points.size()):
		if idx == selected:
			draw_line(Vector2(_x(idx), 6), Vector2(_x(idx), chart_bottom + 1.0), SELECTION, 1.6)
		elif idx == hover:
			draw_line(Vector2(_x(idx), 6), Vector2(_x(idx), chart_bottom + 1.0), QUIET)
		var lane := _lane(points[idx])
		var dot := Vector2(_x(idx), 16.0 + 17.0 * lane)
		if idx != 0:
			draw_circle(dot, 3.7 if idx in [selected, hover] else 2.8, COLORS[lane], true, -1, true)
		else:
			draw_arc(dot, 3.2, 0, TAU, 12, INK, 1.4, true)
		var flags := _flags(points[idx])
		if "разворот" in flags:
			draw_line(dot + Vector2(-4, -6), dot + Vector2(4, -6), Color("#8d301e"), 2.0, true)
		if "встреча" in flags:
			draw_rect(Rect2(dot.x - 3.2, dot.y - 9.0, 6.4, 6.4), MEETING, false, 1.2, true)
		if "жизнь" in flags:
			var apex := dot + Vector2(0, -8.5)
			draw_colored_polygon(PackedVector2Array([
				apex, dot + Vector2(-3.5, -2.5), dot + Vector2(3.5, -2.5)]), LIFE)
		if idx == 0 or idx == points.size() - 1 or (idx % density == 0 and points.size() - idx > density):
			var stamp := str(points[idx].id)
			draw_string(font, Vector2(dot.x - 7, 105), stamp, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, QUIET)
	_draw_metric(font)
	if has_focus():
		draw_rect(Rect2(Vector2.ONE, size - Vector2(2, 2)), SELECTION, false, 1.0)


func _draw_metric(font: Font) -> void:
	if metric.is_empty():
		return
	draw_string(font, Vector2(8, chart_top + 4), "n/N", HORIZONTAL_ALIGNMENT_LEFT, -1, 11, QUIET)
	draw_string(font, Vector2(8, chart_bottom), "—  нет данных", HORIZONTAL_ALIGNMENT_LEFT, -1, 10, QUIET)
	draw_line(Vector2(axis_left, chart_top), Vector2(axis_left + axis_width, chart_top), RULE)
	draw_line(Vector2(axis_left, chart_bottom), Vector2(axis_left + axis_width, chart_bottom), RULE)
	var previous: Variant = null
	for i in range(points.size()):
		var score: Dictionary = points[i].get("measures", {}).get(metric, {})
		var total := int(score.get("N", 0))
		if total == 0:
			previous = null
			draw_line(Vector2(_x(i) - 2, chart_bottom + 4), Vector2(_x(i) + 2, chart_bottom + 4), QUIET, 1)
			continue
		var ratio := float(score.get("n", 0)) / total
		var dot := Vector2(_x(i), lerpf(chart_bottom, chart_top, ratio))
		if previous != null:
			# The stair marks updates at observed events; it does not interpolate behavior.
			var elbow := Vector2(dot.x, previous.y)
			draw_line(previous, elbow, SELECTION, 1.2, true)
			draw_line(elbow, dot, SELECTION, 1.2, true)
		draw_circle(dot, 3.1 if i in [selected, hover] else 2.0, SELECTION, true, -1, true)
		if i == points.size() - 1 or i == selected:
			var label := "%d/%d" % [int(score.get("n", 0)), total]
			var label_x := clampf(dot.x - 16.0, axis_left, size.x - 25.0)
			draw_string(font, Vector2(label_x, dot.y - 5.0), label, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, INK)
		previous = dot


func _index(x: float) -> int:
	return clampi(roundi((x - axis_left) / axis_width * (points.size() - 1)), 0, points.size() - 1)


func _tooltip(index: int) -> String:
	var point: Dictionary = points[index]
	var mark := str(point.id) + "  ·  " + str(point.get("label", ""))
	var score: Dictionary = point.get("measures", {}).get(metric, {})
	if not score.is_empty():
		mark += "\n%d/%d; не классифицировано: %d" % [int(score.get("n", 0)), int(score.get("N", 0)),
			int(score.get("unknown", 0))]
	elif metric.is_empty():
		pass
	else:
		mark += "\n— / —; наблюдений для этой шкалы нет"
	var tags := _flags(point)
	if not tags.is_empty():
		mark += "\n" + ", ".join(tags)
	return mark


func _gui_input(event: InputEvent) -> void:
	if points.is_empty() or axis_width <= 0.0:
		return
	if event is InputEventMouseMotion:
		hover = _index(event.position.x) if event.position.x >= axis_left - 4.0 else -1
		tooltip_text = _tooltip(hover) if hover >= 0 else ""
		queue_redraw()
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT and event.position.x >= axis_left - 4.0:
		grab_focus()
		_choose(_index(event.position.x))
		accept_event()
	elif event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_LEFT: _choose(maxi(0, selected - 1))
			KEY_RIGHT: _choose(mini(points.size() - 1, selected + 1))
			KEY_HOME: _choose(0)
			KEY_END: _choose(points.size() - 1)
			_: return
		accept_event()


func _choose(index: int) -> void:
	selected = index
	tooltip_text = _tooltip(index)
	queue_redraw()
	point_requested.emit(points[index].get("event"))
