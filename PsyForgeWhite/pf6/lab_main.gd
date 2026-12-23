extends SceneTree
## PF6 home: observation of autonomous meetings — not a quest.

const PLAYER := preload("res://pf6/player.gd")
const CLIENT_MAP := preload("res://pf6/client_map.gd")
const LIVES_VIEW := preload("res://pf6/lives_view.gd")
const BOARD := preload("res://pf6/board.gd")
const COMPARE := "res://pf6/compare_view.gd"

const BG := Color("#e7ece9")
const INK := Color("#142e2c")
const MUTED := Color("#4b6460")
const PINE := Color("#1f5c54")
const WHITE := Color("#f7faf8")
const WARN := Color("#7a4a28")

var options: Dictionary = {}
var boot: Dictionary = {}
var bundle: Dictionary = {}
var root_ui: Control
var home: Control
var player: Control
var compare_host: Control
var brand: Label
var method_line: Label
var question: Label
var source_line: Label
var result_line: Label
var trust_line: Label
var watch_btn: Button
var all_btn: Button
var compare_btn: Button
var workshop_btn: Button
var list_host: VBoxContainer
var map_view: Control
var lives_view: Control
var status: Label
var theme := Theme.new()


func _initialize() -> void:
	call_deferred("_start")


func _start() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--") and "=" in arg:
			var fields := arg.substr(2).split("=", true, 1)
			options[fields[0]] = fields[1]
		elif arg.begins_with("--"):
			options[arg.substr(2)] = "1"
	_load_boot()
	_build_theme()
	_build_home()
	if options.has("verify"):
		call_deferred("_verify_and_quit")
	if options.has("capture"):
		call_deferred("_capture_home")


func _load_boot() -> void:
	var path := str(options.get("boot", ""))
	if path.is_empty():
		push_error("PF6: нет --boot=")
		quit(2)
		return
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		push_error("PF6: не читается boot %s" % path)
		quit(2)
		return
	var parsed = JSON.parse_string(file.get_as_text())
	file.close()
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("PF6: boot не объект")
		quit(2)
		return
	boot = parsed
	bundle = boot.get("bundle", {})


func _build_theme() -> void:
	theme.set_default_font_size(16)
	theme.set_color("font_color", "Label", INK)
	var paper := StyleBoxFlat.new()
	paper.bg_color = WHITE
	paper.border_color = Color("#c5d4cf")
	paper.set_border_width_all(1)
	paper.set_corner_radius_all(8)
	paper.set_content_margin_all(8)
	theme.set_stylebox("normal", "Button", paper)
	theme.set_stylebox("hover", "Button", paper)
	theme.set_stylebox("pressed", "Button", paper)
	theme.set_color("font_color", "Button", INK)
	theme.set_color("font_hover_color", "Button", PINE)


func _build_home() -> void:
	root.title = "PsyForge"
	root.size = Vector2i(1440, 900)
	root_ui = Control.new()
	root_ui.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root_ui.theme = theme
	root.add_child(root_ui)

	var bg := ColorRect.new()
	bg.color = BG
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root_ui.add_child(bg)

	home = MarginContainer.new()
	home.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	home.add_theme_constant_override("margin_left", 18)
	home.add_theme_constant_override("margin_right", 18)
	home.add_theme_constant_override("margin_top", 12)
	home.add_theme_constant_override("margin_bottom", 12)
	root_ui.add_child(home)

	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 8)
	col.size_flags_vertical = Control.SIZE_EXPAND_FILL
	home.add_child(col)

	method_line = _label(15, MUTED)
	method_line.text = "Энди"
	col.add_child(method_line)
	question = _label(16, INK)
	source_line = _label(14, MUTED)
	result_line = _label(14, INK)
	trust_line = _label(13, WARN)
	watch_btn = Button.new()
	all_btn = Button.new()
	compare_btn = Button.new()
	workshop_btn = Button.new()
	list_host = VBoxContainer.new()
	status = _label(13, MUTED)

	var board := BOARD.new()
	board.size_flags_vertical = Control.SIZE_EXPAND_FILL
	col.add_child(board)
	board.open_board(boot)
	map_view = board
	lives_view = null

	_refresh_home()
	if options.has("auto-watch"):
		call_deferred("_on_watch")


func _refresh_home() -> void:
	var focus: Dictionary = boot.get("focus_branch", {})
	if str(focus.get("origin", "")) == "constellation":
		_show_constellation(focus)
		return
	var proto: Dictionary = bundle.get("protocol", {})
	var pick: Dictionary = bundle.get("default_pick", {})
	var methods: Dictionary = bundle.get("methods", {})
	var arm := str(pick.get("arm", ""))
	var method_name := str(methods.get(arm, arm if arm else "—"))
	var seed_txt := "—"
	if pick.get("seed") != null:
		seed_txt = str(int(pick.get("seed")))
	method_line.text = "%s · %s · seed %s" % [
		str(bundle.get("display", proto.get("display", "Энди · реконструкция"))),
		method_name,
		seed_txt,
	]
	question.text = str(bundle.get("goal", proto.get("goal", "")))
	var source := str(bundle.get("source", "нет данных"))
	source_line.text = "Источник записи: %s" % source.to_upper()
	var trust: Dictionary = bundle.get("trust", {})
	if trust.get("using_fixture", false):
		trust_line.text = "Неполнота LOCAL: %s" % str(trust.get("reason", ""))
	elif pick.get("incomplete_mark", false):
		trust_line.text = "Запись помечена как неполная · %s" % str(pick.get("pick_reason", ""))
	else:
		trust_line.text = ""
	result_line.text = _brief_result(pick)
	status.text = str(boot.get("status_line", ""))
	_fill_meeting_list()


func _show_lives() -> void:
	if lives_view == null:
		return
	map_view.visible = false
	lives_view.visible = true
	if lives_view.has_method("open_lives"):
		lives_view.open_lives(boot.get("lives", {}))


func _hide_lives() -> void:
	if lives_view:
		lives_view.visible = false
	if map_view:
		map_view.visible = true


func _show_constellation(focus: Dictionary) -> void:
	method_line.text = "Энди · расстановка"
	var request := str(focus.get("request", "")).strip_edges()
	question.text = request if not request.is_empty() else "Запрос не произнесён."
	source_line.text = "Слева ветка освоения: назад и вперёд. Карту можно тащить. Справа — откуда это в деле."
	result_line.text = ""
	if map_view and map_view.has_method("open_map"):
		map_view.open_map(boot.get("client_map", {}))
	trust_line.text = ""
	status.text = str(boot.get("status_line", ""))
	list_host.visible = false


func _brief_result(pick: Dictionary) -> String:
	if pick.get("seed") == null:
		return "Архив пуст. Диагностика: проверьте runs/pf6-first/study и fixture."
	var preview := str(pick.get("preview", ""))
	var note := str(pick.get("trust_note", ""))
	var wave_txt := "?"
	if pick.get("wave") != null:
		wave_txt = str(int(pick.get("wave")))
	var replies_txt := "?"
	if pick.get("reply_count") != null:
		replies_txt = str(int(pick.get("reply_count")))
	var body := "Волна T%s · статус %s · реплик %s." % [
		wave_txt,
		str(pick.get("status", "?")),
		replies_txt,
	]
	if preview:
		body += " «%s»" % preview.substr(0, 160)
	if note:
		body += " · %s" % note
	return body


func _fill_meeting_list() -> void:
	for child in list_host.get_children():
		child.queue_free()
	var meetings: Array = bundle.get("meetings", [])
	for row in meetings:
		if typeof(row) != TYPE_DICTIONARY:
			continue
		if str(row.get("arm", "")) == "T0":
			continue
		var label := "%s · %s · T%s · %s" % [
			str(row.get("seed")),
			str(bundle.get("methods", {}).get(str(row.get("arm")), row.get("arm"))),
			str(row.get("wave")),
			str(row.get("status")),
		]
		var btn := _btn(label, _open_meeting.bind(row))
		list_host.add_child(btn)


func _toggle_list() -> void:
	list_host.visible = not list_host.visible


func _on_watch() -> void:
	var branch: Dictionary = boot.get("focus_branch", {})
	if branch.is_empty():
		var pick: Dictionary = bundle.get("default_pick", {})
		branch = _find_branch(pick.get("seed"), pick.get("arm"))
	if branch.is_empty():
		status.text = "Нет ветки для просмотра."
		return
	_open_player(branch)


func _open_meeting(row: Dictionary) -> void:
	var branch := _find_branch(row.get("seed"), row.get("arm"))
	if branch.is_empty():
		status.text = "Встреча не найдена на диске."
		return
	_open_player(branch)


func _find_branch(seed, arm) -> Dictionary:
	for record in bundle.get("records", []):
		if typeof(record) != TYPE_DICTIONARY:
			continue
		if record.get("seed") == seed and str(record.get("arm")) == str(arm):
			return record
	return {}


func _open_player(branch: Dictionary) -> void:
	if player:
		player.queue_free()
	home.visible = false
	player = PLAYER.new()
	player.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root_ui.add_child(player)
	player.load_branch(bundle.get("protocol", {}), branch)
	player.exited.connect(_back_home)
	player.finished.connect(func() -> void: status.text = "Траектория досмотрена.")
	player.call_deferred("resume_at", 0)
	# autoplay once
	player.call_deferred("_toggle_play")


func _back_home() -> void:
	if player:
		player.queue_free()
		player = null
	home.visible = true
	_refresh_home()


func _on_compare() -> void:
	var pick: Dictionary = bundle.get("default_pick", {})
	var seed = pick.get("seed")
	if seed == null:
		status.text = "Нечего сравнивать."
		return
	# Prefer S vs D for the research question.
	status.text = "Сравнение S/D для seed %s — откройте пару в следующем кадре (модуль compare)." % str(seed)
	if ResourceLoader.exists(COMPARE):
		if compare_host:
			compare_host.queue_free()
		home.visible = false
		compare_host = (load(COMPARE) as GDScript).new()
		compare_host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
		root_ui.add_child(compare_host)
		if compare_host.has_method("open_pair"):
			compare_host.open_pair(bundle, int(seed), "S", "D")
		if compare_host.has_signal("exited"):
			compare_host.exited.connect(_back_from_compare)


func _back_from_compare() -> void:
	if compare_host:
		compare_host.queue_free()
		compare_host = null
	home.visible = true


func _hint_workshop() -> void:
	status.text = "Мастерская PF5: ./start-psyforge.sh case --case-id P-01-LAB --chapter S01"


func _verify_and_quit() -> void:
	var ok: bool = bundle.get("records", []).size() > 0 \
		and bundle.get("default_pick", {}).get("seed") != null
	print("PF6_VERIFY records=%s pick=%s source=%s" % [
		bundle.get("records", []).size(),
		bundle.get("default_pick", {}).get("pick_reason"),
		bundle.get("source"),
	])
	quit(0 if ok else 1)


func _capture_home() -> void:
	await process_frame
	await process_frame
	await create_timer(0.6).timeout
	if options.has("auto-watch"):
		_on_watch()
		await process_frame
		if player and player.has_method("resume_at"):
			player.resume_at(3)
		await process_frame
		await create_timer(2.6).timeout
	var path := str(options.get("capture"))
	var img := root_ui.get_viewport().get_texture().get_image()
	var name := "pf6_player.png" if options.has("auto-watch") else "pf6_home.png"
	img.save_png("%s/%s" % [path, name])
	quit(0)


func _label(size: int, color: Color = INK) -> Label:
	var label := Label.new()
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", color)
	return label


func _btn(text: String, cb: Callable) -> Button:
	var btn := Button.new()
	btn.text = text
	btn.pressed.connect(cb)
	return btn


func _big_btn(text: String, cb: Callable) -> Button:
	var btn := _btn(text, cb)
	btn.custom_minimum_size = Vector2(180, 48)
	return btn
