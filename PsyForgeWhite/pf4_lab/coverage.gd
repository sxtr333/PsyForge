extends VBoxContainer
## LOCAL coverage for a selected seed; aggregates only complete triples across the experiment.

signal picked(step: int, arm: String)

const ARMS := ["C", "A", "B"]
const STEPS := 8
const INK := Color("#172639")
const MUTED := Color("#405671")
const MARKS := {
	"valid": ["✓", "#d5eddf", "#17452b", "валидный ответ"],
	"rejected": ["×", "#f7d8d6", "#7d2c25", "попытка отклонена"],
	"pending": ["…", "#d9e7fc", "#21467c", "ожидается"],
	"missing": ["—", "#edf0f4", "#46566a", "пропуск"],
	"uncertain": ["?", "#fce9be", "#624103", "исход неизвестен"],
}
const LEGACY_CONTENT := {
	"line_empty": "в тексте пустая реплика",
	"note_missing": "в тексте пустая note на учебном ходе",
	"note_extra": "в тексте лишняя note на проверочном ходе",
}


## Uses normalized episodes for both LOCAL versions. current and picked are zero-based.
## The lab owns navigation: use the signal to select the arm and seek both rooms.
func show_coverage(exp: Dictionary, selected_seed: int, current: int, left_arm: String, right_arm := "", compact := false) -> void:
	for child in get_children():
		remove_child(child)
		child.queue_free()
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_theme_constant_override("separation", 5)

	var seeds: Dictionary = {}
	for item in exp.get("seeds", []):
		seeds[int(item)] = true
	var by_turn: Dictionary = {}
	for item in exp.get("episodes", []):
		if not item is Dictionary or not item.has("seed"):
			continue
		var week := int(item.get("step", 0))
		var arm := str(item.get("arm", ""))
		if week < 1 or week > STEPS or arm not in ARMS:
			continue
		var episode_seed := int(item["seed"])
		seeds[episode_seed] = true
		by_turn[Vector3i(episode_seed, week, ARMS.find(arm))] = item

	var complete := 0
	var saved := 0
	var matches := [0, 0, 0]
	for episode_seed in seeds:
		var full := true
		var hits := [0, 0, 0]
		for i in range(ARMS.size()):
			for week in range(1, STEPS + 1):
				var ep: Dictionary = by_turn.get(Vector3i(episode_seed, week, i), {})
				var scored := _is_scored(ep)
				full = full and scored
				if ep.get("valid") == true:
					saved += 1
				if week >= 5 and scored and float(ep["match"]) == 1.0:
					hits[i] += 1
		if full:
			complete += 1
			for i in range(ARMS.size()):
				matches[i] += hits[i]
	var counters: Dictionary = exp.get("counters", {})
	var reserved: Variant = counters.get("reserved", exp.get("reserved"))
	var limit: Variant = counters.get("limit")
	var total := seeds.size() * ARMS.size() * STEPS
	var saved_ratio := "—" if total == 0 else "%d/%d (%d%%)" % [saved, total, roundi(100.0 * saved / total)]
	var version := "LOCAL-v1.1" if exp.get("protocol_version") == "local-pilot-v1.1" else "LOCAL-v1"
	_label(self, "%s · Покрытие · seed %d" % [version, selected_seed], 16, INK)
	_label(self, "Резерв: %s · Полные тройки: %d/%d\nПодтверждено ходов: %s" % [
		_ratio(reserved, limit), complete, seeds.size(), saved_ratio], 12, MUTED)
	if complete > 0:
		var n := complete * 4
		_label(self, "Только коды · оценки человеком нет\nХоды 5–8: C %d/%d · A %d/%d · B %d/%d" % [
			matches[0], n, matches[1], n, matches[2], n], 12, MUTED).name = "CoverageScoringLimits"
	else:
		_label(self, "Код ↔ ключ, ходы 5–8: нет полных троек.", 12, MUTED)
	var grid := GridContainer.new()
	grid.columns = STEPS + 1
	grid.add_theme_constant_override("h_separation", 3)
	grid.add_theme_constant_override("v_separation", 3)
	add_child(grid)
	if compact:
		move_child(grid, 1)
	_label(grid, "Ход", 11, MUTED, true)
	for week in range(1, STEPS + 1):
		_label(grid, str(week), 11, MUTED, true)
	var retries := false
	for i in range(ARMS.size()):
		var arm: String = ARMS[i]
		_label(grid, arm, 13, INK, true)
		for week in range(1, STEPS + 1):
			var ep: Dictionary = by_turn.get(Vector3i(selected_seed, week, i), {})
			var status := _status(ep)
			var retried := status == "valid" and _was_rejected(ep)
			retries = retries or retried
			var selected := week - 1 == current and (arm == left_arm or arm == right_arm)
			_cell(grid, ep, status, arm, week, selected, retried)

	if complete == 0:
		_label(self, "Содержательной человеческой оценки нет.", 12, MUTED)
	_label(self, "✓ ответ · × отклонён · … ожидается\n— пропуск · ? исход неизвестен", 12, MUTED)
	if retries:
		_label(self, "* До валидного ответа была отклонённая попытка.", 12, MUTED)
	for arm in ARMS:
		if arm == left_arm or arm == right_arm:
			var ep: Dictionary = by_turn.get(Vector3i(selected_seed, current + 1, ARMS.find(arm)), {})
			_diagnostic(ep, arm)


func _ratio(used: Variant, limit: Variant) -> String:
	if used == null:
		return "не подтверждён"
	if limit == null:
		return str(int(used))
	return "%d/%d" % [int(used), int(limit)]


func _is_scored(ep: Dictionary) -> bool:
	var match_code: Variant = ep.get("match")
	return ep.get("valid") == true and (match_code is int or match_code is float or match_code is bool) \
		and (float(match_code) == 0.0 or float(match_code) == 1.0)


func _status(ep: Dictionary) -> String:
	if ep.get("valid") == true:
		return "valid"
	var status := str(ep.get("status", ""))
	if MARKS.has(status) and status != "valid":
		return status
	# Old LOCAL has no attempt states; only a recorded failure is a rejection.
	var reason := str(ep.get("missing_reason", "not_recorded"))
	if reason in ["event_mismatch", "score_mismatch", "RuntimeError", "TimeoutError"]:
		return "uncertain"
	return "missing" if reason in ["not_recorded", "", "<null>"] else "rejected"


func _was_rejected(ep: Dictionary) -> bool:
	for item in ep.get("attempts", []):
		if item is Dictionary and item.get("state") == "rejected":
			return true
	return false


func _label(parent: Node, title: String, font_size: int, color: Color, centered := false) -> Label:
	var text := Label.new()
	text.text = title
	text.mouse_filter = Control.MOUSE_FILTER_IGNORE
	text.add_theme_font_size_override("font_size", font_size)
	text.add_theme_color_override("font_color", color)
	if centered:
		text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	else:
		text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	parent.add_child(text)
	return text


func _box(fill: Color, border: Color, width: int) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = fill
	style.border_color = border
	style.set_border_width_all(width)
	style.set_corner_radius_all(4)
	for side in [SIDE_LEFT, SIDE_RIGHT, SIDE_TOP, SIDE_BOTTOM]:
		style.set_content_margin(side, 1)
	return style


func _cell(grid: GridContainer, ep: Dictionary, status: String, arm: String, week: int, selected: bool, retried: bool) -> void:
	var mark: Array = MARKS[status]
	var fill := Color(mark[1])
	var ink := Color(mark[2])
	var button := Button.new()
	button.name = "CoverageCell_%s_%d" % [arm, week]
	button.text = str(mark[0]) + ("*" if retried else "")
	button.tooltip_text = "Ход %d · %s · %s" % [week, arm, mark[3]]
	if retried:
		button.tooltip_text += "\nДо ответа была отклонённая попытка."
	var reason: Variant = ep.get("missing_reason")
	if reason is String and not reason.is_empty():
		button.tooltip_text += "\n" + reason
	var issue := str(LEGACY_CONTENT.get(ep.get("legacy_content_issue"), ""))
	if not issue.is_empty():
		button.tooltip_text += "\n" + issue
	button.custom_minimum_size = Vector2(26, 26)
	button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	button.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	button.add_theme_font_size_override("font_size", 14)
	for state in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		button.add_theme_color_override(state, ink)
	button.add_theme_stylebox_override("normal", _box(fill, INK if selected else fill.darkened(0.13), 2 if selected else 1))
	button.add_theme_stylebox_override("hover", _box(fill.darkened(0.06), INK, 2))
	button.add_theme_stylebox_override("pressed", _box(fill.darkened(0.12), INK, 2))
	button.add_theme_stylebox_override("focus", _box(Color.TRANSPARENT, Color("#2352af"), 2))
	button.pressed.connect(func(): picked.emit(week - 1, arm))
	grid.add_child(button)


func _diagnostic(ep: Dictionary, arm: String) -> void:
	var status := _status(ep)
	var raw: Variant = ep.get("raw") if status in ["rejected", "uncertain"] else null
	var reason: Variant = ep.get("missing_reason")
	# A successful retry still has the rejected text in the earlier attempt.
	if raw == null:
		for attempt in ep.get("attempts", []):
			if attempt is Dictionary and attempt.get("state") == "rejected" and attempt.get("raw") != null:
				raw = attempt["raw"]
				reason = attempt.get("reason")
	if raw == null:
		return
	var text := str(raw) if raw is String else JSON.stringify(raw)
	var excerpt := text.left(700) + ("\n… [сокращено]" if text.length() > 700 else "")
	var heading := "%s · Сырой ответ (диагностика)" % arm
	if reason is String and not reason.is_empty():
		heading += " · " + reason
	var issue := str(LEGACY_CONTENT.get(ep.get("legacy_content_issue"), ""))
	if not issue.is_empty():
		heading += " · " + issue
	_label(self, heading + "\n" + excerpt, 12, MUTED).name = "CoverageDiagnostic_" + arm
