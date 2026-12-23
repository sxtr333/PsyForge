extends SceneTree

const BG := Color("#e8ebe8")
const RESEARCH_CHART := preload("res://pf5/research_chart.gd")
const PF5_PROVENANCE := preload("res://pf5/ui/provenance.gd")
const PF5_CYCLE := preload("res://pf5/ui/research_cycle.gd")
const PF5_STAGE := preload("res://pf5/stage/stage.gd")
const CYCLE_THERAPY := ["meeting", "memory"]
const CYCLE_LIFE := ["outside", "consequence", "retest"]
const INK := Color("#142e2c")
const MUTED := Color("#4b6460")
const PINE := Color("#205952")
const WHITE := Color("#f9fbf8")
const TABS := ["Личность", "Семейная карта", "Психотерапия", "Жизненные события",
	"Динамика", "Память", "Сравнение", "Исследовательские выводы"]
const BASELINE_TITLES := {
	"biography": "Биография", "family": "Семейная система", "past": "Значимые события",
	"parents": "Отношения с родителями", "beliefs": "Убеждения", "contradictions": "Противоречия",
	"responsibility": "Ответственность", "others": "Отношение к окружающим", "self": "Отношение к себе",
	"emotions": "Эмоциональные реакции", "conflict": "Разрешение конфликтов",
	"therapy": "Отношение к психотерапии", "motivation": "Мотивация", "resources": "Ресурсы",
}

var options: Dictionary = {}
var catalog: Dictionary = {}
var packet: Dictionary = {}
var state: Dictionary = {}
var window_ui: MarginContainer
var layout: VBoxContainer
var content: HBoxContainer
var scene_column: VBoxContainer
var inspector: VBoxContainer
var inspector_scroll: ScrollContainer
var actions: HFlowContainer
var tabs: HBoxContainer
var topic: Label
var phase: Label
var caption: Label
var error_line: Label
var status_line: Label
var stage: Control
var stage_peer: Control
var workshop_bar: HFlowContainer
var peer_caption: Label
var active_tab := 0
var brand: Label
var source_button: Button
var archive_button: Button
var local_panel: Button
var local_data: Dictionary = {}
var saved_workshop_packet: Dictionary = {}
var local_pair := 0
var local_condition := "A"
var metric_id := "agreement_break"
var metrics_detail: Label
var metric_chart: Control
var comparison_left: OptionButton
var comparison_right: OptionButton
var comparison_totals: Label
var document_card := ""
var showing_sources := false
var focus := ""
var chapter_menu: OptionButton
var request_number := 0
var capture_dir := ""
var qa_dir := ""
var qa_number := 0
var qa_queued := false
var qa_pending := false
var theme := Theme.new()


func _initialize() -> void:
	call_deferred("_start")


func _start() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--") and "=" in arg:
			var fields := arg.substr(2).split("=", true, 1)
			options[fields[0]] = fields[1]
	var boot: Variant = JSON.parse_string(FileAccess.get_file_as_string(options.get("work", "") + "/boot.json"))
	if not boot is Dictionary or boot.get("schema") != "psyforge.pf5.ui/1":
		push_error("PsyForge PF5: не удалось прочитать стартовые данные.")
		quit(2)
		return
	catalog = boot.catalog
	packet = boot
	state = boot.state
	capture_dir = str(options.get("capture", ""))
	qa_dir = str(options.get("qa", ""))
	root.title = "PsyForge · Энди — исследовательская лаборатория"
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.min_size = Vector2i(850, 620)
	_make_ui()
	_render()
	_error(str(boot.get("notice", "")))
	root.size_changed.connect(_adapt_header)
	_adapt_header()
	if options.get("verify") == "1":
		await process_frame
		print("PF5_UI_BOOT ", state.get("chapter"), " actions=", packet.get("actions", []).size(),
			" source_cards=", _document().get("items", []).size())
		quit(0 if is_instance_valid(inspector) and is_instance_valid(stage)
			and not packet.get("actions", []).is_empty() and _document().get("items", []).size() == 15 else 2)
	elif not capture_dir.is_empty():
		for i in range(8):
			await process_frame
		await RenderingServer.frame_post_draw
		var shot := root.get_texture().get_image()
		var filename := capture_dir.path_join("%dx%d-start.png" % [shot.get_width(), shot.get_height()])
		var result := shot.save_png(filename)
		print("PF5_START_IMAGE ", filename, " result=", result)
		quit(0 if result == OK else 2)


func _style(bg: Color, border := Color.TRANSPARENT, rounding := 10, h := 12, v := 7) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	s.border_color = border
	s.set_border_width_all(1 if border.a > 0 else 0)
	s.set_corner_radius_all(rounding)
	s.content_margin_left = h
	s.content_margin_right = h
	s.content_margin_top = v
	s.content_margin_bottom = v
	return s


func _label(text: String, size := 15, color := INK) -> Label:
	var label := Label.new()
	label.text = text
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", color)
	return label


func _button(text: String, callback: Callable, strong := false) -> Button:
	var button := Button.new()
	button.text = text
	button.pressed.connect(callback)
	button.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	if strong:
		button.add_theme_stylebox_override("normal", _style(PINE, Color.TRANSPARENT, 7))
		button.add_theme_stylebox_override("hover", _style(Color("#286f65"), Color.TRANSPARENT, 7))
		button.add_theme_stylebox_override("pressed", _style(Color("#16433d"), Color.TRANSPARENT, 7))
		for key in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
			button.add_theme_color_override(key, WHITE)
	return button


func _panel(parent: Control, bg_color: Color, expand := false) -> VBoxContainer:
	var shell := PanelContainer.new()
	shell.add_theme_stylebox_override("panel", _style(bg_color, Color("#cad6ce"), 12, 14, 11))
	if expand:
		shell.size_flags_vertical = Control.SIZE_EXPAND_FILL
		shell.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	parent.add_child(shell)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	shell.add_child(box)
	return box


func _make_ui() -> void:
	theme.default_font_size = 14
	for variant in ["normal", "hover", "pressed", "disabled"]:
		var background: Color = WHITE if variant == "normal" else Color("#dcebe3")
		theme.set_stylebox(variant, "Button", _style(background, Color("#adc1b7"), 7))
	theme.set_stylebox("focus", "Button", _style(Color.TRANSPARENT, PINE, 7))
	for key in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		theme.set_color(key, "Button", INK)
	theme.set_color("font_disabled_color", "Button", MUTED)
	RenderingServer.set_default_clear_color(BG)
	window_ui = MarginContainer.new()
	window_ui.theme = theme
	root.add_child(window_ui)
	window_ui.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for direction in ["left", "right", "top", "bottom"]:
		window_ui.add_theme_constant_override("margin_" + direction, 14)
	layout = VBoxContainer.new()
	layout.add_theme_constant_override("separation", 9)
	window_ui.add_child(layout)

	var header := HBoxContainer.new()
	header.add_theme_constant_override("separation", 12)
	layout.add_child(header)
	var title_box := VBoxContainer.new()
	title_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header.add_child(title_box)
	brand = _label("PSYFORGE   /   ЛАБОРАТОРИЯ ПОВЕДЕНИЯ     ·     PF5", 12, PINE)
	brand.autowrap_mode = TextServer.AUTOWRAP_OFF
	title_box.add_child(brand)
	var nameplate := _label("Энди · реконструкция", 29)
	nameplate.autowrap_mode = TextServer.AUTOWRAP_OFF
	title_box.add_child(nameplate)
	source_button = _button("Что известно из статьи", _open_sources)
	source_button.tooltip_text = "Что известно из статьи"
	header.add_child(source_button)
	archive_button = _button("Открыть архив", _open_archive)
	archive_button.tooltip_text = "Открыть архив Романа PF150"
	header.add_child(archive_button)
	local_panel = _button("Запись Qwen", _toggle_local)
	header.add_child(local_panel)
	chapter_menu = OptionButton.new()
	chapter_menu.custom_minimum_size.x = 67
	chapter_menu.fit_to_longest_item = false
	chapter_menu.item_selected.connect(_change_chapter)
	header.add_child(chapter_menu)
	for button in [source_button, archive_button, local_panel, chapter_menu]:
		button.size_flags_vertical = Control.SIZE_SHRINK_CENTER

	# Tab strip must NOT expand vertically — expand=true ate the whole window
	# and left a blank white slab above the 3D stage.
	var tab_row := _panel(layout, WHITE, false)
	tab_row.get_parent().size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	tabs = HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 5)
	tabs.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	tab_row.add_child(tabs)

	content = HBoxContainer.new()
	content.add_theme_constant_override("separation", 9)
	content.size_flags_vertical = Control.SIZE_EXPAND_FILL
	layout.add_child(content)
	scene_column = _panel(content, WHITE, true)
	scene_column.get_parent().size_flags_stretch_ratio = 1.55
	var head := HBoxContainer.new()
	topic = _label("", 19)
	topic.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	phase = _label("", 12, PINE)
	phase.autowrap_mode = TextServer.AUTOWRAP_OFF
	head.add_child(topic)
	head.add_child(phase)
	scene_column.add_child(head)
	workshop_bar = HFlowContainer.new()
	workshop_bar.add_theme_constant_override("h_separation", 5)
	workshop_bar.add_theme_constant_override("v_separation", 5)
	scene_column.add_child(workshop_bar)
	var stage_row := HBoxContainer.new()
	stage_row.add_theme_constant_override("separation", 6)
	stage_row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scene_column.add_child(stage_row)
	stage = _make_stage()
	stage.size_flags_vertical = Control.SIZE_EXPAND_FILL
	stage.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	stage_row.add_child(stage)
	stage_peer = _make_stage(false)
	stage_peer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	stage_row.add_child(stage_peer)
	stage_peer.hide()
	peer_caption = _label("", 12, PINE)
	peer_caption.hide()
	scene_column.add_child(peer_caption)
	caption = _label("", 15, MUTED)
	caption.custom_minimum_size.y = 42
	scene_column.add_child(caption)
	actions = HFlowContainer.new()
	actions.add_theme_constant_override("h_separation", 6)
	actions.add_theme_constant_override("v_separation", 5)
	scene_column.add_child(actions)

	var inspector_shell := _panel(content, WHITE, true)
	inspector_shell.get_parent().custom_minimum_size.x = 322
	var eyebrow := _label("ИССЛЕДОВАНИЕ   /   " + "P-01-LAB", 12, PINE)
	inspector_shell.add_child(eyebrow)
	var scroll := ScrollContainer.new()
	inspector_scroll = scroll
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	inspector_shell.add_child(scroll)
	inspector = VBoxContainer.new()
	inspector.add_theme_constant_override("separation", 10)
	inspector.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(inspector)
	error_line = _label("", 13, Color("#862e29"))
	error_line.visible = false
	layout.add_child(error_line)
	status_line = _label("", 13, PINE)
	status_line.hide()
	layout.add_child(status_line)
	layout.add_child(_label("Реконструкция P-01-LAB  ·  Документ P-01 — отдельно  ·  Не оценка лечения и не прогноз о реальном человеке", 12, MUTED))


func _make_stage(interactive := true) -> Control:
	var view := PF5_STAGE.new()
	if interactive:
		view.placement_requested.connect(_placement_requested)
		view.placement_rejected.connect(_error)
	return view


func _adapt_header() -> void:
	var compact := root.size.x < 1040
	var tight := root.size.x <= 920
	brand.text = "PSYFORGE   /   PF5" if compact else "PSYFORGE   /   ЛАБОРАТОРИЯ ПОВЕДЕНИЯ     ·     PF5"
	source_button.text = "Статья" if compact else "Что известно из статьи"
	archive_button.text = "Архив" if compact else "Открыть архив"
	if content.get_child_count() > 1:
		content.get_child(1).custom_minimum_size.x = 284 if tight else 300
	_queue_qa()


func _tab_button(title: String, callback: Callable, strong: bool) -> Button:
	var item := _button(title, callback, strong)
	item.add_theme_font_size_override("font_size", 11)
	# Keep a real hit target: clipped 16px pills were unusable for X11 and for people.
	item.clip_text = false
	item.text_overrun_behavior = TextServer.OVERRUN_NO_TRIMMING
	item.custom_minimum_size = Vector2(72, 28)
	item.tooltip_text = title
	item.add_theme_stylebox_override("normal", _style(PINE if strong else WHITE,
		Color.TRANSPARENT if strong else Color("#adc1b7"), 6, 8, 5))
	item.add_theme_stylebox_override("hover", _style(Color("#286f65") if strong else Color("#dcebe3"),
		Color.TRANSPARENT if strong else Color("#adc1b7"), 6, 8, 5))
	item.add_theme_stylebox_override("focus", _style(Color.TRANSPARENT, PINE, 6, 8, 5))
	return item


func _clear(node: Node) -> void:
	for child in node.get_children():
		node.remove_child(child)
		child.queue_free()


func _workshop() -> Dictionary:
	return catalog.get("workshop", {})


func _document() -> Dictionary:
	return catalog.get("document", {})


func _chapter() -> Dictionary:
	for row in _workshop().get("chapters", []):
		if row.get("id") == state.get("chapter"):
			return row
	return {}


func _open_sources() -> void:
	showing_sources = true
	document_card = ""
	_render_inspector()
	inspector_scroll.set_deferred("scroll_vertical", 0)
	_refresh_peers()


func _open_archive() -> void:
	var script_path: String = str(options.get("workspace", "")).path_join("start-psyforge.sh")
	if OS.create_process(script_path, ["case", "--case-id", "R-01"]) < 0:
		_error("Не удалось открыть окно архива Романа.")


func _toggle_local() -> void:
	if not local_data.is_empty():
		local_data = {}
		local_panel.text = "Запись Qwen"
		_apply(saved_workshop_packet)
		return
	var result := _request({"op": "local"})
	if result.is_empty():
		return
	saved_workshop_packet = packet
	local_data = result.get("local", {})
	local_panel.text = "К мастерской"
	_show_local_branch(0, "A")


func _show_local_branch(index: int, condition: String) -> void:
	local_pair = index
	local_condition = condition
	var pair: Dictionary = local_data.pivots[index]
	_apply(pair.branches[condition])


func _select_tab(index: int) -> void:
	active_tab = index
	showing_sources = false
	_render_inspector()
	inspector_scroll.set_deferred("scroll_vertical", 0)
	_refresh_peers()


func _error(text: String) -> void:
	error_line.text = text
	error_line.visible = not text.is_empty()
	_queue_qa()


func _queue_qa() -> void:
	if qa_dir.is_empty():
		return
	if qa_queued:
		qa_pending = true
		return
	qa_queued = true
	call_deferred("_dump_qa")


func _control_rect(control: Control) -> Array:
	var viewport_rect := control.get_global_transform_with_canvas() * Rect2(Vector2.ZERO, control.size)
	var screen_pos := Vector2(DisplayServer.window_get_position(root.get_window_id()))
	var screen_rect := root.get_final_transform() * viewport_rect
	return [screen_rect.position.x + screen_pos.x, screen_rect.position.y + screen_pos.y,
		screen_rect.size.x, screen_rect.size.y]


func _find_controls(node: Node, result: Array) -> void:
	if node is ConfirmationDialog and (node as Window).visible:
		var dialog := node as ConfirmationDialog
		var ok: Button = dialog.get_ok_button()
		if ok != null and not ok.text.is_empty():
			result.append({"text": ok.text, "name": ok.name, "rect": _control_rect(ok), "disabled": ok.disabled})
		var cancel: Button = dialog.get_cancel_button()
		if cancel != null and not cancel.text.is_empty():
			result.append({"text": cancel.text, "name": cancel.name, "rect": _control_rect(cancel), "disabled": cancel.disabled})
	if node is Button and (node as Button).is_visible_in_tree() and not (node as Button).text.is_empty():
		result.append({"text": node.text, "name": node.name, "rect": _control_rect(node), "disabled": node.disabled})
	for child in node.get_children():
		_find_controls(child, result)


func _dump_qa() -> void:
	await process_frame
	await process_frame
	qa_queued = false
	qa_number += 1
	var controls: Array = []
	_find_controls(window_ui, controls)
	var poses := {}
	var figure_centers := {}
	if stage.has_method("figure_pose"):
		for fid in ["f1", "f2", "f3"]:
			var pose: Dictionary = stage.call("figure_pose", fid)
			if not pose.is_empty():
				poses[fid] = pose
				var local: Vector2 = stage.room.camera.unproject_position(
					stage.room.to_global(Vector3(float(pose.x), .78, float(pose.z))))
				var offset: Array = _control_rect(stage)
				figure_centers[fid] = [local.x * offset[2] / stage.viewport.size.x + offset[0],
					local.y * offset[3] / stage.viewport.size.y + offset[1]]
	var stage_qa := {}
	if stage.has_method("get_selected_figure"):
		stage_qa["selected_figure"] = stage.call("get_selected_figure")
	if stage.room != null:
		stage_qa["ring_visible"] = stage.room.ring.visible
	var data := {"revision": qa_number, "controls": controls, "state": state, "focus": focus, "poses": poses,
		"stage": _control_rect(stage), "stage_qa": stage_qa, "error": error_line.text, "tab": TABS[active_tab],
		"caption": caption.text, "window": [root.size.x, root.size.y], "sources": showing_sources,
		"document_card": document_card, "figure_centers": figure_centers, "comparison_peer_visible": stage_peer.visible,
		"status": status_line.text,
		"inspector_scroll": _control_rect(inspector_scroll) if is_instance_valid(inspector_scroll) else [],
		"window_handle": DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE, root.get_window_id())}
	if active_tab == 4 and is_instance_valid(metric_chart) and metric_chart.is_visible_in_tree():
		data["chart"] = _control_rect(metric_chart)
		data["chart_points"] = metric_chart.points.map(func(point: Dictionary) -> Variant: return point.event)
	var path := qa_dir.path_join("visible.json")
	var temp := FileAccess.open(path + ".tmp", FileAccess.WRITE)
	if temp == null:
		return
	temp.store_string(JSON.stringify(data))
	temp.close()
	DirAccess.rename_absolute(path + ".tmp", path)
	if qa_pending:
		qa_pending = false
		_queue_qa()


func _placement_requested(x: float, z: float, yaw: float) -> void:
	if not focus.is_empty() or not stage.has_method("get_selected_figure"):
		return
	var fid: String = stage.call("get_selected_figure")
	_apply(_request({"op": "place", "payload": {"figure_id": fid, "x": x, "z": z, "yaw": yaw}}))


func _invoke(action: String, payload: Variant = null) -> void:
	if action == "custom_question" or action == "write_letter":
		_prompt_action(action, payload)
		return
	_apply(_request({"op": "act", "action": action, "payload": payload}))


func _prompt_action(action: String, payload: Variant) -> void:
	# Inline panel (not Window dialog): OK/Cancel stay in the same control tree
	# so X11 QA hits the real screen rects.
	var question := action == "custom_question"
	var shell := PanelContainer.new()
	shell.name = "Pf5Prompt"
	shell.add_theme_stylebox_override("panel", _style(WHITE, PINE, 10, 14, 12))
	shell.set_anchors_preset(Control.PRESET_CENTER)
	shell.custom_minimum_size = Vector2(460, 220)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	shell.add_child(box)
	box.add_child(_label("Реплика ведущей · USER" if question else "Закрытый черновик · USER", 15, PINE))
	var editor := TextEdit.new()
	editor.custom_minimum_size = Vector2(418, 110)
	editor.placeholder_text = "Реплика до 160 символов" if question else "Текст виден только владельцу черновика"
	editor.text = str(payload.get("line", "")) if question and payload is Dictionary else ""
	box.add_child(editor)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("h_separation", 8)
	box.add_child(row)
	var cancel := _button("Отмена", func() -> void:
		shell.queue_free()
		_queue_qa())
	var ok := _button("Сказать" if question else "Сохранить для себя", func() -> void:
		var draft := editor.text
		shell.queue_free()
		var key := "line" if question else "text"
		_apply(_request({"op": "act", "action": action, "payload": {key: draft}})), true)
	row.add_child(cancel)
	row.add_child(ok)
	window_ui.add_child(shell)
	editor.grab_focus()
	_queue_qa()


func _apply(result: Dictionary) -> void:
	if result.is_empty():
		return
	state = result.state
	packet = result
	focus = ""
	_render()
	status_line.text = str(result.get("notice", ""))
	status_line.visible = not status_line.text.is_empty()


func _change_chapter(selected: int) -> void:
	var chapter: String = str(chapter_menu.get_item_metadata(selected))
	if state.get("chapter") == chapter:
		return
	if state.get("phase") == "before_meeting":
		_workshop_call("new", {"chapter": chapter})
		return
	var dialog := ConfirmationDialog.new()
	dialog.title = "Открыть " + chapter + " как отдельный сеанс?"
	dialog.dialog_text = "Так глава начнётся с исходного состояния. Для продолжения уже пройденной истории воспользуйтесь кнопкой перехода после окончания главы."
	dialog.ok_button_text = "Открыть отдельно"
	dialog.cancel_button_text = "Отмена"
	window_ui.add_child(dialog)
	dialog.confirmed.connect(func() -> void:
		dialog.queue_free()
		_workshop_call("new", {"chapter": chapter}))
	dialog.canceled.connect(func() -> void:
		dialog.queue_free()
		_render())
	dialog.popup_centered()


func _request(data: Dictionary) -> Dictionary:
	request_number += 1
	var base: String = str(options.get("work", "")).path_join(str(request_number))
	var file := FileAccess.open(base + ".req", FileAccess.WRITE)
	if file == null:
		_error("Не удалось записать локальное действие.")
		return {}
	file.store_string(JSON.stringify(data))
	file.close()
	var output: Array = []
	var script_path: String = str(options.get("workspace")).path_join("psyforge/pf5/bridge.py")
	var code := OS.execute(str(options.get("python")), ["-B", script_path,
		"--request", base + ".req", "--response", base + ".res", "--store", str(options.get("store")),
		"--session", str(options.get("work")).path_join("session.json")],
		output, true)
	if code != 0:
		push_warning("PF5 local bridge exit %d: %s" % [code, str(output)])
	var result: Variant = JSON.parse_string(FileAccess.get_file_as_string(base + ".res")) if code == 0 else null
	status_line.hide()
	if not result is Dictionary or not result.get("ok", false):
		_error(str(result.get("error", "Локальный обработчик вернул ошибку.") if result is Dictionary else "Локальный обработчик недоступен."))
		return {}
	_error("")
	return result


func _render() -> void:
	var row := _chapter()
	chapter_menu.clear()
	chapter_menu.visible = local_data.is_empty()
	for chapter in _workshop().get("chapters", []):
		var id := str(chapter.get("id"))
		var available: bool = id in packet.get("chapters", [])
		chapter_menu.add_item(id if available else id + " · не готова")
		var at := chapter_menu.item_count - 1
		chapter_menu.set_item_metadata(at, id)
		chapter_menu.set_item_disabled(at, not available)
		if id == state.get("chapter"):
			chapter_menu.select(at)
	topic.text = str(row.get("id", state.get("chapter", ""))) + "  /  " + str(row.get("title", "Мастерская"))
	phase.text = str(state.get("world_id", "W1")) + "   ·   СЦЕНА"
	if not local_data.is_empty():
		phase.text = "LOCAL   ·   " + local_condition
	var events: Array = state.get("events", [])
	caption.text = str(state.get("notice", events.back().get("line", "") if not events.is_empty() else row.get("setup", "")))
	_render_stage(state, str(events.back().get("actor_id", "")) if not events.is_empty() else "")
	_render_workshop_bar()
	_refresh_peers()
	_clear(actions)
	for descriptor in packet.get("actions", []):
		if descriptor is Dictionary and descriptor.has("id"):
			var id := str(descriptor.id)
			var payload: Variant = descriptor.get("payload")
			if id != "preview_placement" or not stage.has_method("get_selected_figure"):
				actions.add_child(_button(str(descriptor.get("label", id)), _invoke.bind(id, payload), actions.get_child_count() == 0))
	if not packet.get("runtime", true):
		actions.add_child(_label("Предпросмотр источников и комнаты. Интерактивность ещё не подключена.", 13, MUTED))
	_render_inspector()


func _workshop_call(op: String, extra: Dictionary = {}) -> void:
	var request := {"op": op}
	request.merge(extra)
	_apply(_request(request))


func _confirm_new_no_channel() -> void:
	var dialog := ConfirmationDialog.new()
	dialog.title = "Контроль · канал недоступен"
	dialog.dialog_text = "Откроется независимая S01. Предыдущий сеанс можно сохранить перед переходом. В этом сценарии отправленный запрос не будет доставлен."
	dialog.ok_button_text = "Начать контроль"
	dialog.cancel_button_text = "Отмена"
	window_ui.add_child(dialog)
	dialog.confirmed.connect(func() -> void:
		dialog.queue_free()
		_workshop_call("new", {"chapter": "S01", "channel": false}))
	dialog.canceled.connect(dialog.queue_free)
	dialog.popup_centered()


func _render_workshop_bar() -> void:
	_clear(workshop_bar)
	if not local_data.is_empty():
		for index in range(local_data.pivots.size()):
			var seed := str(int(local_data.pivots[index].seed))
			workshop_bar.add_child(_button(seed, _show_local_branch.bind(index, local_condition), index == local_pair))
		for condition in ["A", "B"]:
			workshop_bar.add_child(_button(condition, _show_local_branch.bind(local_pair, condition), condition == local_condition))
		var mode := _label("LOCAL · только чтение", 12, PINE)
		mode.autowrap_mode = TextServer.AUTOWRAP_OFF
		mode.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		mode.tooltip_text = str(local_data.get("model", "")) + "  ·  " + str(local_data.get("digest", ""))
		workshop_bar.add_child(mode)
		return
	var info: Dictionary = packet.get("workshop_status", {})
	if info.is_empty():
		return
	var current := str(info.get("active", "main"))
	var other := "variant" if current == "main" else "main"
	if other in info.get("variants", []):
		var title := "К исходному" if other == "main" else "К варианту"
		workshop_bar.add_child(_button(title, _workshop_call.bind("switch", {"branch": other})))
	elif info.get("can_fork") and (state.get("phase") == "outside_choice" or _find_w2_decision(state) != ""):
		workshop_bar.add_child(_button("Создать вариант", _workshop_call.bind("fork", {})))
	if state.get("phase") != "before_meeting":
		workshop_bar.add_child(_button("Сохранить сеанс", _workshop_call.bind("save", {})))
	if packet.get("has_save", false):
		workshop_bar.add_child(_button("Продолжить сохранённое", _workshop_call.bind("resume", {})))
	if info.get("can_continue", false):
		var current_chapter := str(state.get("chapter", ""))
		for chapter in packet.get("chapters", []):
			var id := str(chapter)
			if id > current_chapter:
				workshop_bar.add_child(_button("Продолжить историю · " + id, _workshop_call.bind("continue", {"chapter": id}), true))
				break
	if state.get("chapter") == "S01":
		if info.get("channels", true) and state.get("phase") == "before_meeting":
			workshop_bar.add_child(_button("Контроль: без канала", _confirm_new_no_channel))
		elif not info.get("channels", true):
			workshop_bar.add_child(_label("Канал недоступен", 12, MUTED))


func _find_w2_decision(branch: Dictionary) -> String:
	for event in branch.get("events", []):
		if event.get("world_id") == "W2" and event.get("type") == "outside_decision":
			return str(event.get("id", ""))
	return ""


func _refresh_peers() -> void:
	var compare: Dictionary = packet.get("comparison", {})
	var show_peer := active_tab == 6 and not showing_sources and not compare.is_empty()
	stage_peer.visible = show_peer
	peer_caption.visible = show_peer
	if not show_peer:
		return
	var peer: Dictionary = compare.get("peer_state", {})
	var pair: bool = packet.get("workshop_status", {}).get("active", "main") == "main"
	peer_caption.text = ("Слева: исходный · справа: вариант" if pair else "Слева: вариант · справа: исходный")
	_render_stage(peer, "", true, stage_peer)


func _render_stage(snapshot: Dictionary, speaker := "", historical := false, target: Control = null) -> void:
	if target == null:
		target = stage
	if not target.has_method("render"):
		return
	var facts: Dictionary = snapshot.get("facts", {})
	var scene_id := str(snapshot.get("world_id", "W1"))
	var local_phase := str(snapshot.get("phase", ""))
	var figures: Dictionary = snapshot.get("figures", {}).duplicate(true)
	var objects: Dictionary = snapshot.get("objects", {}).duplicate(true)
	var roles: Dictionary = snapshot.get("roles", {})
	var placing := not historical and local_phase in ["placement", "space"] and not roles.is_empty()
	for fid in figures:
		figures[fid]["visible"] = (placing and roles.has(fid)) or (scene_id == "W1" and bool(figures[fid].get("placed", false)))
		figures[fid]["placeable"] = placing and roles.has(fid)
	for id in objects:
		if objects[id].get("holder") in ["notice_board", "channel"]:
			objects[id]["holder"] = "table"
		var status: String = str(objects[id].get("status", ""))
		objects[id]["status"] = str({"visible": "", "absent": "", "submitted": "отправлен", "received": "",
			"undelivered": "не доставлен", "schedule_changed": "изменена", "blank": "чистый",
			"sealed": "закрыт", "draft": "черновик", "deleted": ""}.get(status, status))
	var projection := {
		"client_present": true, "guide_present": bool(facts.get("guide_present", false)),
		"active_speaker": speaker, "figures": figures, "objects": objects,
		"location": "Отделение · повтор" if scene_id == "W4" else "Отделение · вне встречи" if scene_id == "W2" else "Кабинет · возвращение" if scene_id == "W3" else "Кабинет",
		"placement_enabled": placing, "read_only": historical,
	}
	target.call("render", projection)


func _render_inspector() -> void:
	_clear(tabs)
	for index in range(TABS.size()):
		tabs.add_child(_tab_button(TABS[index], _select_tab.bind(index), index == active_tab and not showing_sources))
	_clear(inspector)
	_queue_qa()
	if showing_sources:
		_render_sources()
		return
	inspector.add_child(_label(TABS[active_tab], 20))
	match active_tab:
		0: _render_person()
		1: _render_family()
		2: _render_events(false)
		3: _render_events(true)
		4: _render_dynamics()
		5: _render_memory()
		6: _render_comparison()
		7: _render_report()


func _render_person() -> void:
	inspector.add_child(_label("Каталог baseline · только заявления с явной provenance; без домыслов.", 13, MUTED))
	inspector.add_child(_label(PF5_PROVENANCE.headline({"provenance": "SYNTHETIC", "scope": "t0"}), 11, PINE))
	inspector.add_child(_label(str(_workshop().get("profile", ""))))
	inspector.add_child(_label(PF5_PROVENANCE.headline({"provenance": "SYNTHETIC", "scope": "t0",
		"source_kind": "авторская рабочая формулировка"}), 11, PINE))
	inspector.add_child(_label(str(_workshop().get("request", ""))))
	inspector.add_child(_button("Документальные карточки P-01", _open_sources))
	var baseline: Dictionary = catalog.get("baseline", {})
	for key in baseline:
		inspector.add_child(_label(str(BASELINE_TITLES.get(key, key)), 17))
		for claim in baseline[key]:
			_render_claim(claim)


func _render_claim(claim: Dictionary) -> void:
	inspector.add_child(_label(PF5_PROVENANCE.headline(claim), 11, PINE))
	inspector.add_child(_label(str(claim.get("text", claim.get("label", ""))), 14, MUTED))
	for reference in claim.get("citation_ids", []):
		var id := str(reference)
		inspector.add_child(_button("Карточка " + id, _open_card.bind(id)))


func _render_sources() -> void:
	var data := _document()
	inspector.add_child(_label("Источники · P-01", 21))
	inspector.add_child(_label(str(data.get("citation", "")) + "\nDOI: " + str(data.get("doi", "")), 13, MUTED))
	if not document_card.is_empty():
		for selected in data.get("items", []):
			if str(selected.id) == document_card:
				_render_document_card(selected, data)
				break
	inspector.add_child(_label("Все карточки документа", 14, PINE))
	for item in data.get("items", []):
		var id := str(item.get("id", ""))
		inspector.add_child(_button(id + "  ·  " + str(item.get("period", "")), _open_card.bind(id), id == document_card))


func _render_document_card(item: Dictionary, data: Dictionary) -> void:
	var source_kind := str(item.get("kind", ""))
	var origin := "INTERPRETATION" if source_kind in ["интерпретация", "оценка авторов"] else "DOCUMENTED"
	inspector.add_child(_label(str(item.id) + "  ·  " + origin + "  ·  PDF с. " + str(item.get("page", "")), 12, PINE))
	inspector.add_child(_label(str(item.get("text", "")), 16))
	inspector.add_child(_label(source_kind + "  ·  " + str(data.get("locator", "")), 12, MUTED))
	var pdf := str(data.get("url", "")) + "#page=" + str(int(item.get("page", 1)))
	inspector.add_child(_button("Открыть страницу PDF в браузере", _open_pdf.bind(pdf)))


func _open_pdf(url: String) -> void:
	if url.begins_with("https://www.akkerdistel.nl/"):
		OS.shell_open(url)


func _open_card(id: String) -> void:
	showing_sources = true
	document_card = id
	_render_inspector()
	inspector_scroll.set_deferred("scroll_vertical", 0)
	_refresh_peers()


func _render_family() -> void:
	var entries: Dictionary = catalog.get("family", {})
	if entries.is_empty():
		inspector.add_child(_label("Карта пока не построена. Позиции участников в комнате не отражают отношения семьи.", 15, MUTED))
	else:
		inspector.add_child(_label("Узлы и связи — только из каталога family; позы в комнате не эквивалентны.", 14, MUTED))
		for node in entries.get("nodes", []):
			_render_claim(node)
		for edge in entries.get("edges", []):
			inspector.add_child(_label(str(edge.get("label", "")), 15))
			_render_claim(edge)


func _render_events(outside: bool) -> void:
	# Keep the live Qwen jump above the cycle list so it stays on-screen without hunting.
	if not local_data.is_empty():
		inspector.add_child(_label("LOCAL-PF5 · запись независимых ответов  ·  " + local_condition, 13, PINE))
		var latest: Variant = packet.get("latest")
		if latest is Dictionary:
			inspector.add_child(_label(str(latest.line), 17))
			inspector.add_child(_button("К реплике Qwen · " + str(latest.action), _focus_event.bind(latest.id), true))
			inspector.add_child(_label("Ход " + str(latest.get("attempt_ref", "")) + "  ·  текст и код не прошли человеческую разметку", 12, MUTED))
	_render_cycle(outside)
	var count := 0
	inspector.add_child(_label("Журнал по фазе", 15, PINE))
	for event in state.get("events", []):
		if (event.get("world_id") in ["W2", "W4"]) != outside:
			continue
		var id := str(event.get("id", ""))
		inspector.add_child(_button(id.left(7) + "  ·  " + str(event.get("source", "unknown")), _focus_event.bind(id)))
		inspector.add_child(_label(str(event.get("line", ""))))
		var refs := PackedStringArray()
		for reference in event.get("cause_refs", []):
			refs.append(str(reference).left(7))
		for reference in event.get("memory_refs", []):
			refs.append("память:" + str(reference).left(7))
		if not refs.is_empty():
			inspector.add_child(_label("Ссылки: " + ", ".join(refs), 12, MUTED))
		count += 1
	if count == 0:
		inspector.add_child(_label("В этой фазе цикла пока нет зафиксированных событий.", 15, MUTED))


func _render_cycle(outside: bool) -> void:
	var view: Dictionary = packet.get("cycle", {})
	if view.is_empty():
		_render_research_cycle(CYCLE_LIFE if outside else CYCLE_THERAPY)
		return
	inspector.add_child(_label("Встреча → память → вне кабинета → последствие → повтор", 14, PINE))
	inspector.add_child(_label(str(view.get("note", "")), 12, MUTED))
	var titles: Dictionary = view.get("titles", {})
	var wanted := ["meeting", "experience", "memory", "next_meeting"] if not outside else [
		"outside", "decision", "consequence", "retest"]
	var shown := 0
	for marker in view.get("markers", []):
		if not (str(marker.get("stage", "")) in wanted):
			continue
		shown += 1
		var id := str(marker.get("event", ""))
		var stage := str(marker.get("stage", ""))
		var title := str(marker.get("title", titles.get(stage, stage)))
		var lead := "● " if marker.get("first_of_stage", false) else "○ "
		inspector.add_child(_button(lead + title.left(34) + "  ·  " + id.left(7), _focus_event.bind(id), true))
		inspector.add_child(_label(str(marker.get("line", "")), 14))
		if marker.get("simulator_rule") != null:
			inspector.add_child(_label(str(marker.simulator_rule), 12, MUTED))
	for gap in view.get("word_action", []):
		if not outside and str(gap.get("kind", "")) != "divergent":
			continue
		inspector.add_child(_label("Слова и действие", 14, PINE))
		inspector.add_child(_label(str(gap.get("text", "")), 13))
		for reference in gap.get("refs", []):
			inspector.add_child(_button(str(reference).left(7), _focus_event.bind(str(reference))))
	if shown == 0:
		inspector.add_child(_label("На этом отрезке цикл ещё не заполнен.", 13, MUTED))
	var missing: Array = view.get("missing", [])
	if not missing.is_empty():
		inspector.add_child(_label("Пока нет этапов: " + ", ".join(missing), 12, MUTED))


func _render_research_cycle(accent_steps: Array) -> void:
	for row in PF5_CYCLE.build(state.get("events", [])):
		var strong: bool = row.id in accent_steps
		inspector.add_child(_label(str(row.title) + "  ·  " + str(row.note), 14 if strong else 13,
			PINE if strong else MUTED))
		if row.events.is_empty():
			inspector.add_child(_label("— нет записи", 12, MUTED))
			continue
		for event in row.events:
			var id := str(event.get("id", ""))
			inspector.add_child(_button(id.left(7), _focus_event.bind(id), strong))
			inspector.add_child(_label(str(event.get("line", "")), 13))


func _render_dynamics() -> void:
	var projection: Dictionary = packet.get("research", {})
	var points: Array = projection.get("points", [])
	if points.is_empty():
		inspector.add_child(_label("Динамика появится после первых наблюдаемых действий.", 15, MUTED))
		return
	inspector.add_child(_label("Ось времени T0…T%d · доли n/N, не процент «выздоровления»." % (points.size() - 1), 13, MUTED))
	inspector.add_child(_label("□ встреча  ·  ▲ жизнь  ·  ― разворот  ·  пунктир — нет данных по шкале", 11, MUTED))
	var selector := OptionButton.new()
	selector.fit_to_longest_item = false
	for metric in projection.get("definitions", []):
		var title := str(metric.title)
		if metric.id == "agreement_break":
			title = "Договорённость: уточнение"
		selector.add_item(title)
		var pos := selector.item_count - 1
		selector.set_item_metadata(pos, metric.id)
		if metric.id == metric_id:
			selector.select(pos)
	selector.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	inspector.add_child(selector)
	metric_chart = RESEARCH_CHART.new()
	inspector.add_child(metric_chart)
	metric_chart.configure(projection, metric_id, focus)
	metric_chart.point_requested.connect(_focus_event)
	inspector.add_child(_label("Клик по точке открывает кадр 3D. Сравнение ниже — любые две отметки T.", 12, MUTED))
	metrics_detail = _label("", 13, MUTED)
	inspector.add_child(metrics_detail)
	var peer: Array = packet.get("comparison", {}).get("peer_research", {}).get("points", [])
	comparison_left = _point_select(points, "Текущий")
	comparison_right = _point_select(points, "Текущий")
	for point in peer:
		comparison_right.add_item("Второй · " + str(point.id) + " · " + str(point.get("label", "")).left(30))
		comparison_right.set_item_metadata(comparison_right.item_count - 1, point)
	comparison_left.select(0)
	comparison_right.select(points.size() - 1)
	var selectors := HBoxContainer.new()
	inspector.add_child(_label("Сравнение любых двух точек", 15))
	inspector.add_child(selectors)
	selectors.add_child(comparison_left)
	selectors.add_child(comparison_right)
	comparison_totals = _label("", 14)
	inspector.add_child(comparison_totals)
	comparison_left.item_selected.connect(_metric_comparison)
	comparison_right.item_selected.connect(_metric_comparison)
	selector.item_selected.connect(_select_metric.bind(selector))
	_set_metric_detail()
	_metric_comparison()


func _point_select(points: Array, tag: String) -> OptionButton:
	var select := OptionButton.new()
	select.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	select.fit_to_longest_item = false
	select.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	for point in points:
		select.add_item(tag + " · " + str(point.id))
		select.set_item_metadata(select.item_count - 1, point)
	return select


func _select_metric(index: int, selector: OptionButton) -> void:
	metric_id = str(selector.get_item_metadata(index))
	metric_chart.configure(packet.get("research", {}), metric_id, focus)
	_set_metric_detail()
	_metric_comparison()


func _set_metric_detail() -> void:
	for metric in packet.get("research", {}).get("definitions", []):
		if metric.id != metric_id:
			continue
		metrics_detail.text = str(metric.opportunity) + ". " + str(metric.limit) + "\n" + str(metric.baseline)
		return


func _metric_comparison(_index := 0) -> void:
	var first: Dictionary = comparison_left.get_item_metadata(comparison_left.selected)
	var second: Dictionary = comparison_right.get_item_metadata(comparison_right.selected)
	var a: Dictionary = first.measures.get(metric_id, {})
	var b: Dictionary = second.measures.get(metric_id, {})
	var n1 := int(a.get("N", 0))
	var n2 := int(b.get("N", 0))
	var msg := "Недостаточно данных"
	if n1 != 0 and n2 != 0:
		if _metric_contexts(a) != _metric_contexts(b):
			msg = "Разный состав наблюдений"
		else:
			var gap := int(b.n) * n1 - int(a.n) * n2
			msg = "Доля не изменилась" if gap == 0 else "Действие стало чаще" if gap > 0 else "Действие стало реже"
	comparison_totals.text = "%s: %d/%d  ·  %s: %d/%d\n%s  ·  не классифицировано: %d / %d" % [
		str(first.id), int(a.get("n", 0)), n1, str(second.id), int(b.get("n", 0)), n2,
		msg, int(a.get("unknown", 0)), int(b.get("unknown", 0))]


func _metric_contexts(value: Dictionary) -> Dictionary:
	var contexts := {}
	for row in value.get("rows", []):
		if row.get("result") != null:
			contexts[str(row.get("context", ""))] = true
	return contexts


func _focus_event(id: Variant) -> void:
	focus = "T0" if id == null else str(id)
	if is_instance_valid(metric_chart):
		metric_chart.configure(packet.get("research", {}), metric_id, focus)
	_clear(actions)
	actions.add_child(_button("К текущей сцене", _return_live, true))
	_queue_qa()
	if id == null:
		caption.text = "T0 · состояние до начала; наблюдаемых действий нет."
		phase.text = "T0   ·   ИСТОРИЯ"
		_render_stage(state.get("t0", {}), "", true)
		return
	for event in state.get("events", []):
		if str(event.get("id")) == focus:
			caption.text = focus.left(5) + "  ·  " + str(event.get("line", ""))
			phase.text = str(event.get("world_id", "")) + "   ·   ИСТОРИЯ"
			_render_stage(event.get("snapshot", {}), str(event.get("actor_id", "")), true)
			return


func _return_live() -> void:
	focus = ""
	_render()


func _render_memory() -> void:
	var scope := str(packet.get("memory", {}).get("scope",
		"Публичный журнал выбранной ветки. Цитата в разговоре — отдельное согласие."))
	inspector.add_child(_label(scope, 13, MUTED))
	var quoted := 0
	for event in state.get("events", []):
		if not event.has("quote"):
			continue
		quoted += 1
		inspector.add_child(_label("«" + str(event.quote) + "»", 16))
		for reference in event.get("memory_refs", []):
			var rid := str(reference)
			inspector.add_child(_button("К исходной реплике " + rid.left(7), _focus_event.bind(rid), true))
	if quoted == 0:
		inspector.add_child(_label("Разрешённой точной цитаты пока нет. Это не отсутствие опыта.", 13, MUTED))
	var ledger: Dictionary = packet.get("memory", {})
	if ledger.is_empty():
		return
	for category in ledger.get("categories", []):
		inspector.add_child(_label(str(category.title), 16, PINE))
		if category.entries.is_empty():
			inspector.add_child(_label("Нет подходящей записи. Это не доказательство отсутствия опыта.", 13, MUTED))
			continue
		for item in category.entries:
			_render_memory_entry(item, str(category.id) in ["open_contradictions", "contradictions"])


func _render_memory_entry(item: Dictionary, contradiction: bool) -> void:
	inspector.add_child(_label(str(item.label) + "  ·  " + str(item.authorship), 12, PINE))
	if contradiction and not str(item.get("previous", "")).is_empty():
		var prior := _event_line(str(item.previous))
		if not prior.is_empty():
			inspector.add_child(_label("Было сказано: «" + prior + "»", 13, MUTED))
			inspector.add_child(_label("Позже в другом контексте: «" + str(item.text) + "»", 14))
		else:
			inspector.add_child(_label(str(item.text), 14))
	else:
		inspector.add_child(_label(str(item.text), 14))
	for reference in item.get("related", []):
		var rid := str(reference)
		inspector.add_child(_button("Связь " + rid.left(7), _focus_event.bind(rid)))
	var id := str(item.event)
	inspector.add_child(_button(str(item.chapter) + " / " + id.left(7), _historical_link.bind(str(item.branch), id)))


func _event_line(event_id: String) -> String:
	for event in state.get("events", []):
		if str(event.get("id", "")) == event_id:
			return str(event.get("line", ""))
	for prior in packet.get("campaign_history", []):
		for event in prior.get("events", []):
			if str(event.get("id", "")) == event_id:
				return str(event.get("line", ""))
	return ""


func _historical_link(branch_id: String, id: String) -> void:
	if branch_id == str(state.get("branch_id", "")):
		_focus_event(id)
		return
	for prior in packet.get("campaign_history", []):
		if str(prior.get("branch", "")) != branch_id:
			continue
		for event in prior.get("events", []):
			if str(event.id) == id:
				focus = id
				_clear(actions)
				actions.add_child(_button("К текущей сцене", _return_live, true))
				caption.text = str(prior.chapter) + " · " + id.left(5) + "  /  " + str(event.line)
				phase.text = str(prior.chapter) + "   ·   ИСТОРИЯ"
				_render_stage(event.get("snapshot", {}), str(event.get("actor_id", "")), true)
				_queue_qa()
				return


func _render_report() -> void:
	inspector.add_child(_label("chapter_report · ссылки на события ветки, без клинических выводов.", 13, MUTED))
	var hypo: Variant = packet.get("hypothesis")
	if hypo is Dictionary:
		inspector.add_child(_label("Проверка гипотезы после встречи", 16, PINE))
		inspector.add_child(_label(str(hypo.get("caveat", "")), 12, MUTED))
		var checks: Dictionary = hypo.get("checks", {})
		for key in checks:
			var row: Dictionary = checks[key]
			var value: Variant = row.get("value")
			var shown := "нет данных" if value == null else ("да" if value == true else ("нет" if value == false else str(value)))
			inspector.add_child(_label(str(key) + ": " + shown, 13))
			inspector.add_child(_label(str(row.get("note", "")), 11, MUTED))
			for reference in row.get("event_refs", []):
				inspector.add_child(_button(str(reference).left(7), _focus_event.bind(str(reference))))
	var rows: Array = packet.get("report", [])
	if rows.is_empty():
		inspector.add_child(_label("Отчёт станет доступен после первого события главы.", 15, MUTED))
		return
	for row in rows:
		inspector.add_child(_label(str(row.get("title", "")), 16, PINE))
		var body := str(row.get("text", "")).strip_edges()
		if body.is_empty():
			body = "— нет зафиксированного текста для раздела"
		inspector.add_child(_label(body, 14))
		var refs: Array = row.get("refs", [])
		if refs.is_empty():
			continue
		var citations := HFlowContainer.new()
		citations.add_theme_constant_override("h_separation", 4)
		citations.add_theme_constant_override("v_separation", 4)
		inspector.add_child(citations)
		for reference in refs:
			var id := str(reference)
			citations.add_child(_button(id.left(7), _focus_event.bind(id)))


func _render_comparison() -> void:
	if not local_data.is_empty():
		_render_local_comparison()
		return
	var comparison: Dictionary = packet.get("comparison", {})
	if comparison.is_empty():
		inspector.add_child(_label("На W2 нажмите «Создать вариант». Исходное решение и его история сохранятся; внешние условия фиксированы.", 15, MUTED))
		return
	var same_world: bool = comparison.get("world_equal", false)
	var common: Dictionary = comparison.get("shared", {})
	inspector.add_child(_label("Внешние условия совпадают" if same_world else "Внешние условия различаются", 15))
	inspector.add_child(_label("%d событий общего прошлого  ·  SHA %s" % [int(common.get("count", 0)), str(common.get("hash", "")).left(12)], 12, MUTED))
	for side in ["left", "right"]:
		var branch: Dictionary = comparison.get(side, {})
		inspector.add_child(_label("Слева" if side == "left" else "Справа", 13, PINE))
		var choice: Variant = branch.get("choice")
		var delivery: Variant = branch.get("result")
		inspector.add_child(_label(str(choice.get("line", "")) if choice is Dictionary else "Решение ещё не принято."))
		if delivery is Dictionary:
			inspector.add_child(_label(str(delivery.get("line", "")), 14, MUTED))
		elif state.get("chapter") == "S01" and choice is Dictionary and choice.get("action") in ["wait", "abstain"]:
			inspector.add_child(_label("Запрос не отправлен. Квитанции нет.", 14, MUTED))
		elif state.get("chapter") == "S01" and choice is Dictionary:
			inspector.add_child(_label("Проверка доставки ещё не выполнена.", 14, MUTED))
	if comparison.get("left", {}).get("result") != null or comparison.get("right", {}).get("result") != null:
		inspector.add_child(_button("Почему отличается?", _show_causes, true))
	if comparison.get("left", {}).get("choice") != null or comparison.get("right", {}).get("choice") != null:
		inspector.add_child(_button("Показать обе сцены W2", _compare_w2))
	if state.get("chapter") == "S01":
		inspector.add_child(_label("Квитанция в этой модели создаётся только после отправки и при работающем канале. Она не подтверждает время и не свидетельствует об эффекте встречи.", 13, MUTED))


func _render_local_comparison() -> void:
	var stats: Dictionary = local_data.get("stats", {})
	inspector.add_child(_label("Локальная серия · " + str(local_data.get("status", "")), 16))
	inspector.add_child(_label("Пары: %d из %d зарегистрировано, %d пригодно для Δ." % [
		int(stats.get("complete_pairs", 0)), int(stats.get("planned_pairs", 0)), int(stats.get("eligible_pairs", 0))]))
	var delta: Variant = stats.get("delta_pp")
	inspector.add_child(_label("B−A: не вычисляется" if delta == null else "B−A: %+.1f п.п." % float(delta)))
	inspector.add_child(_label("Вызовы: %d  ·  принято: %d  ·  отказов: %d  ·  неизвестно: %d  ·  технических ошибок: %d" % [
		int(stats.get("attempts", 0)), int(stats.get("valid_turns", 0)), int(stats.get("refusals", 0)),
		int(stats.get("unknown_outcomes", 0)), int(stats.get("technical_errors", 0))], 13, MUTED))
	inspector.add_child(_label("Y: 1 — отправить запрос, 0 — выждать, прочерк — исход не определён. Это действие языковой модели, не оценка лечения.", 13, MUTED))
	inspector.add_child(_label("Остановка определяется полем action. Машинная метка pause не равна подтверждённому отказу участника.", 13, MUTED))
	if delta == null:
		inspector.add_child(_label("Нулевая / отсутствующая Δ — не конец исследования. Кандидаты проверки:", 14, PINE))
		var checks: Array = stats.get("null_delta_checks", [])
		if checks.is_empty():
			inspector.add_child(_label("· нет пар с Y; возможны остановка цепочки, одинаковый код действия, малая выборка", 13, MUTED))
		else:
			for item in checks:
				var text := str(item.get("text", item)) if item is Dictionary else str(item)
				inspector.add_child(_label("· " + text, 13, MUTED))
	for row in local_data.get("pivots", []):
		var line := str(int(row.seed))
		for condition in ["A", "B"]:
			var branch: Dictionary = row.branches[condition]
			var outcome: Variant = branch.get("Y")
			line += "   %s: %s" % [condition, "—" if outcome == null else str(int(outcome))]
		inspector.add_child(_label(line, 15, PINE))


func _show_causes() -> void:
	var comparison: Dictionary = packet.get("comparison", {})
	for side in ["left", "right"]:
		var summary: Dictionary = comparison.get(side, {})
		var cause: Variant = summary.get("cause")
		if cause is Dictionary:
			var text := ("Слева: " if side == "left" else "Справа: ") + str(cause.get("label", ""))
			var encoded := PackedStringArray()
			for reference in cause.get("chain", []):
				encoded.append(str(reference).left(5))
			if not encoded.is_empty():
				text += "  " + " → ".join(encoded)
			inspector.add_child(_label(text, 14, PINE))
	_compare_w2()


func _compare_w2() -> void:
	var comparison: Dictionary = packet.get("comparison", {})
	var a: Dictionary = comparison.get("left", {})
	var b: Dictionary = comparison.get("right", {})
	var left: Variant = a.get("result") if a.get("result") != null else a.get("choice")
	var right: Variant = b.get("result") if b.get("result") != null else b.get("choice")
	if left is Dictionary:
		_focus_event(left.id)
	if right is Dictionary:
		_render_stage(right.get("snapshot", {}), str(right.get("actor_id", "")), true, stage_peer)
	_queue_qa()
