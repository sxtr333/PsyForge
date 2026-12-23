extends Control
## PF4 case chrome — стиль PsyForgeWhite (hud.gd), без режима студии.

const MOOD_STYLE := preload("res://visual/mood_style.gd")
const HUD := preload("res://pf4_ui/case_hud.gd")

var room
var buttons := {}

const INK := "19202b"
const BLUE := "2854ca"
const MID := "556175"
const LINE := "d5dae2"
const PALE := "eef1f6"
const W := "ffffff"
var face := ThemeDB.fallback_font


func _panel(r: Rect2, c: String, radius: int = 0) -> void:
	if radius == 0:
		draw_rect(r, Color(c))
	else:
		var style := StyleBoxFlat.new()
		style.set_corner_radius_all(radius)
		style.bg_color = Color(c)
		draw_style_box(style, r)


func _rule(a: Vector2, b: Vector2, c: String, width: float = 1.0) -> void:
	draw_line(a, b, Color(c), width, true)


func _txt(
	t: Variant,
	x: float,
	y: float,
	size: int,
	c: String = INK,
	width: float = 400.0,
	center: bool = false
) -> void:
	var s := str(t).replace("\n", " ")
	var fs := size
	while fs > 14 and face.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width:
		fs -= 1
	if face.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width:
		while s.length() > 1 and face.get_string_size(s + "…", HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width:
			s = s.left(-1)
		s += "…"
	var a := HORIZONTAL_ALIGNMENT_CENTER if center else HORIZONTAL_ALIGNMENT_LEFT
	draw_string(face, Vector2(x, y + fs * 0.35), s, a, width, fs, Color(c))


func _btn(key: String, t: String, x: float, y: float, w: float, active: bool = false, h: float = 42.0) -> void:
	var r := Rect2(x, y, w, h)
	var hover := r.has_point(get_local_mouse_position())
	buttons[key] = r
	_panel(r, INK if active else ("dce3f0" if hover else PALE), 7)
	_txt(t, x, y + h * 0.5, 17, W if active else INK, w, true)


func scrub(x: float) -> void:
	if room == null:
		return
	room.seek_seconds(HUD.scrub_seconds(x, room.TIMING.BEAT, room._step_count()))
	room._emit_step(room.step_index())


func click(pos: Vector2) -> bool:
	if room == null:
		return false
	if HUD.scrub_rect(size.x, size.y).has_point(pos):
		room.scrubbing = true
		scrub(pos.x)
		return true
	for key in buttons:
		if buttons[key].has_point(pos):
			return HUD.apply_room_command(room, key)
	return HUD.header_hit_test(pos, size.y)


func _draw() -> void:
	if room == null or not room.hud_visible:
		return
	buttons.clear()
	var w := size.x
	var h := size.y
	_panel(Rect2(0, 0, w, 80), W)
	_rule(Vector2(0, 79), Vector2(w, 79), LINE)
	for k in range(3):
		_panel(Rect2(34 + k * 8, 28 - k * 3, 5, 25), BLUE)
	_txt("PsyForge", 71, 39, 26)
	_rule(Vector2(214, 24), Vector2(214, 56), LINE)
	_txt("PF4 case · %s" % HUD.origin_badge(room.origin_label), 239, 32, 16, MID, minf(280.0, w - 260.0))
	if room.experiment_id != "":
		_txt(room.experiment_id, 239, 50, 14, MID, 280.0)
	if room.case_seed != 0:
		_txt("seed %d" % room.case_seed, 500, 40, 16, MID, 120.0)
	var x_arm := 620.0
	for arm in room.arms:
		_btn("arm:%s" % arm, arm, x_arm, 18, 46.0, room.branch == arm)
		x_arm += 52.0
	_btn("together", "Вместе" if not room.together else "Вместе ✓", x_arm + 8, 18, 98.0, room.together)
	_btn("divergence:text", "текст" if room.divergence_criterion != "text" else "текст ✓", x_arm + 114, 18, 72.0, room.divergence_criterion == "text")
	var div_lbl := HUD.divergence_button_label(room.divergence_step)
	_btn("first_divergence", div_lbl, w - 248.0, 18, 134.0)
	_btn("camera", "Общий вид" if room.pitch > 1.3 else "Сверху", w - 106.0, 18, 96.0)
	for tag in room.tags:
		var r: Rect2 = tag[0]
		var active: bool = tag[3]
		_panel(r, BLUE if active else W, 5)
		if not active:
			_rule(r.position + Vector2(1, 1), r.position + Vector2(r.size.x, 1), LINE, 1.2)
			_rule(r.position + Vector2(1, r.size.y), r.position + Vector2(r.size.x, r.size.y), LINE, 1.2)
		_txt(tag[2], r.position.x, r.get_center().y, 16, W if active else INK, r.size.x, true)
		var mood: String = tag[5] if tag.size() > 5 else ""
		if mood != "":
			var mw := clampf(18.0 + mood.length() * 9.0, 52.0, 120.0)
			var mr := Rect2(r.end.x + 6.0, r.position.y + 2.0, mw, 22.0)
			_panel(mr, MOOD_STYLE.bg(mood), 5)
			_txt(mood, mr.position.x, mr.get_center().y, 13, MOOD_STYLE.fg(mood), mw, true)
	_panel(Rect2(0, h - 138.0, w, 138.0), W)
	_rule(Vector2(0, h - 138.0), Vector2(w, h - 138.0), LINE)
	var step: int = room.step_index()
	var line: Dictionary = room._frame(room.branch, step)
	_txt(line.get("speaker", ""), 35, h - 99.0, 21, BLUE, 160.0)
	if line.get("action") is String:
		_txt("действие: %s" % line.action, 200, h - 99.0, 15, MID, 200.0)
	_txt(line.get("line", ""), 330, h - 99.0, 20, INK, w - 380.0)
	_btn("prev", "‹", 35, h - 67.0, 48.0)
	_btn("play", "Пауза" if room.playing else "Пуск", 89, h - 67.0, 84.0, true)
	_btn("next", "›", 179, h - 67.0, 48.0)
	_btn("speed", str(room.speed).trim_suffix(".0") + "×", 233, h - 67.0, 59.0)
	var n: int = maxi(1, room._step_count())
	var at: float = HUD.timeline_playhead_x(room.seconds, room.TIMING.BEAT, n)
	_rule(Vector2(310, h - 45.0), Vector2(1252, h - 45.0), LINE, 4)
	_rule(Vector2(310, h - 45.0), Vector2(at, h - 45.0), BLUE, 4)
	var dx := HUD.divergence_marker_x(room.divergence_step, n)
	if dx >= 0.0:
		_rule(Vector2(dx, h - 56.0), Vector2(dx, h - 34.0), INK, 2)
	_panel(Rect2(at - 6, h - 51.0, 12, 12), BLUE, 6)
	_txt("Шаг  %02d / %02d" % [step + 1, n], 1278, h - 45.0, 17, MID, 148.0)
	if room.session_meta.get("control_synthetic", false):
		_txt("ветка C = копия A (нет export)", 35, h - 22.0, 14, MID, 420.0)
	_txt("H — HUD   Space — пуск   A/B/C — ветка   D — расхождение", 520, h - 22.0, 14, MID, w - 540.0)
	if room.file_error != "":
		_panel(Rect2(20, 90, w - 40, 66), W, 7)
		_txt(room.file_error, 43, 123, 18, "953929", w - 200.0)