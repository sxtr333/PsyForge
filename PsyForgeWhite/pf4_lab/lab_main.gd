extends SceneTree

const ROOM_VIEW := preload("res://pf4_lab/room_view.gd")
const PLOT := preload("res://pf4_lab/plot.gd")
const RELATIONS := preload("res://pf4_lab/relations.gd")
const COVERAGE := preload("res://pf4_lab/coverage.gd")
const LIFE := preload("res://pf4_lab/life_panel.gd")
const STORY_BRIDGE := preload("res://pf4_lab/story_panel.gd")
const INK := Color("#172639")
const MUTED := Color("#4b5e76")
const BLUE := Color("#2352af")
const EPISODE_SECONDS := 3.2
const ARMS := ["C", "A", "B"]
const ARM_TEXT := {"C": "C · тема", "A": "A · две позиции", "B": "B · если — то"}
const ACTIONS := {"listen": "выслушать", "ask": "уточнить", "respect": "уважить отказ", "agree": "договориться", "defer": "отложить", "pause": "пауза", "plan": "план", "skip": "пропуск"}
const STORY_CHOICES := {
	"agree": "Дать обещание", "ask": "Уточнить", "defer": "Оставить открытым",
	"notify": "Сообщить в срок", "wait": "Не сообщать",
	"respect": "Принять отказ", "pause": "Взять паузу",
}
const MISSING := {
	"not_recorded": "ход не записан",
	"awaiting_turn": "ход ещё не выполнен",
	"branch_ended_after_rejection": "ветка остановлена после брака формата",
	"reserved_no_response_yet": "запрос зарезервирован, ответ пока не сохранён",
	"reserved_outcome_unknown": "исход запроса неизвестен",
	"missing_reserved_attempt": "запись зарезервированного вызова отсутствует",
	"unreadable_journal": "журнал не читается",
	"invalid_attempt": "запись попытки недостоверна",
	"plan_unavailable": "план не подтверждён",
}

class LabKeyboard extends Node:
	var handle: Callable

	func _input(event: InputEvent) -> void:
		handle.call(event)

var options: Dictionary = {}
var data: Dictionary
var exp: Dictionary
var seed := 0
var record: Dictionary
var lookup: Dictionary = {}
var n_steps := 0
var step := 0
var arm := "A"
var other_arm := "B"
var together := false
var use_text := false
var playing := false
var event_phase := false
var phase_button: Button
var painted_event := false
var paused_offset := -1.0
var reached_end := false
var speed := 1.0
var elapsed := 0.0
var focus := -1
var focus_side := 0
var focused_actor := ""
var tab := 0
var document_card := false
var hud_visible := true
var window_mode_before_fullscreen := Window.MODE_WINDOWED
var free_camera := false
var camera_lock: Button
var story_entry: Button
var story_error := ""
var story_explanation: Dictionary = {}
var story_bridge := STORY_BRIDGE.new()
var story_partner_filter := ""
var story_search_open := false
var story_search_query := ""
var timeline_reveal_queued := false
var local_coverage := true
var local_default_views: Dictionary = {}

var page: VBoxContainer
var head: VBoxContainer
var toolbar: HFlowContainer
var compact_toolbar_theme: Theme
var exp_select: OptionButton
var seed_select: OptionButton
var arm_select: OptionButton
var other_select: OptionButton
var pair_button: Button
var criterion: Button
var divergence: Button
var banner: Label
var body: HBoxContainer
var left: VBoxContainer
var right: VBoxContainer
var views: Array = []
var scene_badges: Array[Label] = []
var sidebar: PanelContainer
var sidebar_button: Button
var panel_scroll: ScrollContainer
var panel_body: VBoxContainer
var map_graph: Control
var case_relation_index := -1
var case_relation_detail: Label
var panel_tabs: Array[Button] = []
var footer: VBoxContainer
var event_scroll: ScrollContainer
var event_line: Label
var replies: Array[Label] = []
var reply_scrolls: Array[ScrollContainer] = []
var reply_cards: Array[PanelContainer] = []
var side_prompts: Array[Label] = []
var side_prompt_scrolls: Array[ScrollContainer] = []
var scrubber: HSlider
var step_label: Label
var play_button: Button
var speed_button: Button
var status: Label
var theme := Theme.new()


func _initialize() -> void:
	call_deferred("_start")


func _start() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--") and "=" in arg:
			var fields := arg.substr(2).split("=", true, 1)
			options[fields[0]] = fields[1]
	var raw: Variant = JSON.parse_string(FileAccess.get_file_as_string(str(options.get("lab-data", ""))))
	if not raw is Dictionary or raw.get("schema") != "pf4-lab-v1" or not raw.get("experiments") is Array:
		push_error("PsyForge case: не удалось открыть данные лаборатории")
		quit(2)
		return
	data = raw
	story_bridge.python_executable = str(options.get("story-python", ""))
	story_bridge.store_directory = str(options.get("story-save", ""))
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.title = "PsyForge · Лаборатория Романа R-01"
	root.min_size = Vector2i(850, 620)
	_build_ui()
	var selected := 0
	for i in range(data.experiments.size()):
		var id := str(data.experiments[i].id)
		exp_select.add_item(_experiment_name(data.experiments[i]))
		if id == str(data.get("default_experiment", "")):
			selected = i
	story_entry.visible = _experiment_index("STORY") >= 0
	if data.experiments.is_empty() or not _select_experiment(selected):
		push_error("PsyForge case: не найдено ни одной доступной записи")
		quit(2)
		return
	# Consume lab shortcuts in the input pipeline, before a focused widget also acts on them.
	var keyboard := LabKeyboard.new()
	keyboard.handle = _key
	root.add_child(keyboard)
	root.size_changed.connect(_resize)
	process_frame.connect(_tick)
	_resize()
	if options.get("verify", "") == "1":
		await process_frame
		_verify()
	elif options.has("capture-dir"):
		await _capture()
	elif options.has("perf-out"):
		await _measure()


func _style(bg: String, border := "", rounding := 8, x := 10, y := 6) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = Color(bg)
	s.set_corner_radius_all(rounding)
	if border != "":
		s.border_color = Color(border)
		s.set_border_width_all(1)
	s.content_margin_left = x
	s.content_margin_right = x
	s.content_margin_top = y
	s.content_margin_bottom = y
	return s


func _build_ui() -> void:
	var bg := PanelContainer.new()
	bg.add_theme_stylebox_override("panel", _style("eef2f8", "", 0, 0, 0))
	root.add_child(bg)
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var margins := MarginContainer.new()
	for side in ["top", "bottom", "left", "right"]:
		margins.add_theme_constant_override("margin_" + side, 12)
	bg.add_child(margins)
	theme.default_font_size = 15
	for cls in ["Button", "OptionButton", "MenuButton"]:
		for state in ["font_color", "font_hover_color", "font_pressed_color", "font_hover_pressed_color", "font_focus_color"]:
			theme.set_color(state, cls, INK)
		theme.set_color("font_disabled_color", cls, MUTED)
		theme.set_stylebox("normal", cls, _style("ffffff", "cad5e4"))
		theme.set_stylebox("hover", cls, _style("e4edfc", "9fb6da"))
		theme.set_stylebox("pressed", cls, _style("d4e4ff", "6591d2"))
		theme.set_stylebox("hover_pressed", cls, _style("c9ddff", "5785c9"))
		theme.set_stylebox("disabled", cls, _style("f2f5fa", "dce4ef"))
	theme.set_color("font_color", "Label", INK)
	page = _column(margins, 8)
	page.theme = theme
	head = _column(page, 5)
	var title_row := _row(head, 8)
	var title := _label(title_row, "PsyForge  /  Лаборатория Романа", 24)
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	story_entry = _button(title_row, "Жизнь Романа", _open_story)
	story_entry.name = "RomanLife"
	_label(title_row, "R-01  ·  ВЫМЫШЛЕННЫЙ СЛУЧАЙ", 13, MUTED)
	toolbar = HFlowContainer.new()
	compact_toolbar_theme = theme.duplicate() as Theme
	for cls in ["Button", "OptionButton", "MenuButton"]:
		for state in ["normal", "hover", "pressed", "disabled"]:
			var compact_box := theme.get_stylebox(state, cls).duplicate() as StyleBoxFlat
			compact_box.content_margin_left = 6
			compact_box.content_margin_right = 6
			compact_toolbar_theme.set_stylebox(state, cls, compact_box)
	toolbar.add_theme_constant_override("h_separation", 5)
	toolbar.add_theme_constant_override("v_separation", 4)
	head.add_child(toolbar)
	exp_select = _option(toolbar, "Протокол и источник записи")
	exp_select.item_selected.connect(_select_experiment)
	seed_select = _option(toolbar, "Ключ сценария / seed")
	seed_select.item_selected.connect(_select_seed)
	arm_select = _option(toolbar, "Условие слева")
	arm_select.item_selected.connect(_select_arm)
	pair_button = _button(toolbar, "Вместе", _toggle_pair, true)
	other_select = _option(toolbar, "Условие справа")
	other_select.item_selected.connect(_select_other)
	other_select.hide()
	criterion = _button(toolbar, "Действие", _toggle_criterion, true)
	divergence = _button(toolbar, "К отличию", _jump_difference)
	var camera_preset := _button(toolbar, "Камера", _toggle_camera)
	camera_preset.tooltip_text = "Переключить вид сверху и под углом"
	camera_lock = _button(toolbar, "Связаны", _toggle_camera_link, true)
	camera_lock.tooltip_text = "Камеры связаны: ПКМ и колёсико действуют на обе комнаты"
	camera_lock.hide()
	sidebar_button = _button(toolbar, "Панель", _toggle_sidebar, true)
	sidebar_button.set_pressed_no_signal(true)
	banner = _label(head, "", 13, MUTED, true)
	body = _row(page, 7)
	body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left = _make_view(body)
	right = _make_view(body)
	right.hide()
	sidebar = _card(body)
	sidebar.custom_minimum_size.x = 340
	var panel := _column(sidebar, 7)
	var tabs := _row(panel, 4)
	for id in ["Карта", "График", "P-01", "Память"]:
		panel_tabs.append(_button(tabs, id, _set_tab.bind(panel_tabs.size()), true))
	panel_scroll = ScrollContainer.new()
	panel_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	panel_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	panel.add_child(panel_scroll)
	panel_body = _column(panel_scroll, 8)
	panel_body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	footer = _column(_card(page), 6)
	event_scroll = _bounded_text(footer, 39)
	event_line = _label(event_scroll, "", 15, MUTED, true)
	var reply_row := _row(footer, 7)
	for i in range(2):
		var card := _card(reply_row, "f0f5ff" if i == 0 else "fff4ef")
		card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		reply_cards.append(card)
		var transcript := _column(card, 5)
		var prompt_scroll := _bounded_text(transcript, 43)
		prompt_scroll.hide()
		side_prompt_scrolls.append(prompt_scroll)
		side_prompts.append(_label(prompt_scroll, "", 14, MUTED, true))
		var reply_scroll := _bounded_text(transcript, 82)
		reply_scrolls.append(reply_scroll)
		var reply := _label(reply_scroll, "", 16, INK, true)
		replies.append(reply)
	reply_cards[1].hide()
	var controls := _row(footer, 6)
	_button(controls, "‹", _seek_delta.bind(-1))
	play_button = _button(controls, "Пуск", _toggle_play, true)
	_button(controls, "›", _seek_delta.bind(1))
	speed_button = _button(controls, "1×", _change_speed)
	phase_button = _button(controls, "Ответ", _toggle_phase, true)
	phase_button.tooltip_text = "Переключить между ситуацией и ответом на том же шаге"
	scrubber = HSlider.new()
	scrubber.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scrubber.step = 1
	scrubber.value_changed.connect(func(value: float): _seek(int(value)))
	controls.add_child(scrubber)
	step_label = _label(controls, "", 14, MUTED)
	status = _label(footer, "", 12, MUTED)


func _column(parent: Node, gap: int) -> VBoxContainer:
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", gap)
	parent.add_child(box)
	return box


func _row(parent: Node, gap: int) -> HBoxContainer:
	var box := HBoxContainer.new()
	box.add_theme_constant_override("separation", gap)
	parent.add_child(box)
	return box


func _card(parent: Node, bg := "ffffff") -> PanelContainer:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", _style(bg, "d3ddec", 9, 10, 7))
	parent.add_child(p)
	return p


func _button(parent: Node, text: String, action: Callable, toggle := false) -> Button:
	var b := Button.new()
	b.text = text
	b.toggle_mode = toggle
	b.focus_mode = Control.FOCUS_CLICK
	b.pressed.connect(action)
	parent.add_child(b)
	return b


func _option(parent: Node, tip: String) -> OptionButton:
	var b := OptionButton.new()
	b.tooltip_text = tip
	b.focus_mode = Control.FOCUS_CLICK
	parent.add_child(b)
	return b


func _label(parent: Node, text: String, font_size: int, color := INK, wrap := false) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", font_size)
	label.add_theme_color_override("font_color", color)
	if wrap:
		label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	parent.add_child(label)
	return label


func _bounded_text(parent: Node, height: int) -> ScrollContainer:
	var scroll := ScrollContainer.new()
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	scroll.custom_minimum_size.y = height
	parent.add_child(scroll)
	return scroll


func _make_view(parent: Node) -> VBoxContainer:
	var wrapper := _column(parent, 0)
	wrapper.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	wrapper.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var frame := _card(wrapper)
	frame.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	frame.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var col := _column(frame, 3)
	var label := _label(col, "", 14, BLUE)
	scene_badges.append(label)
	var scene := ROOM_VIEW.new()
	col.add_child(scene)
	scene.focused.connect(_focus.bind(views.size()))
	scene.camera_changed.connect(_move_camera.bind(views.size()))
	views.append(scene)
	return wrapper


func _resize() -> void:
	sidebar.custom_minimum_size.x = 330 if root.size.x < 1300 else (390 if root.size.x < 1700 else 480)
	var compact := _compact_layout()
	if compact != (toolbar.theme == compact_toolbar_theme):
		toolbar.theme = compact_toolbar_theme if compact else null
		toolbar.add_theme_constant_override("h_separation", 3 if compact else 5)
		exp_select.fit_to_longest_item = not compact
		exp_select.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS if compact else TextServer.OVERRUN_NO_TRIMMING
		_size_source_menu()
		var story: bool = exp.get("origin") == "story"
		if tab == (0 if story else 1):
			_refresh_panel()
	_size_transcript(side_prompt_scrolls[0].visible, painted_event)
	_queue_timeline_reveal()


func _compact_layout() -> bool:
	return root.size.x < 1000


func _size_source_menu() -> void:
	exp_select.custom_minimum_size.x = (150 if exp.get("origin") == "story" else 112) if _compact_layout() else 0


func _size_transcript(split_prompt: bool, is_event: bool) -> void:
	# In the smallest story window both the heading and the speech may wrap.
	var compact_story: bool = _compact_layout() and exp.get("origin") == "story"
	# In Situation use part of the blank reply space for the common incoming text.
	# The combined height stays the same, so the two cameras do not jump at the reply.
	var expand_context := compact_story and is_event and not split_prompt
	event_scroll.custom_minimum_size.y = 25 if split_prompt else (76 if expand_context else 39)
	var height := (76 if compact_story else 54) if split_prompt else (102 if compact_story else 82)
	if expand_context:
		height -= 37
	var font_size := 15 if compact_story else 16
	for i in range(reply_scrolls.size()):
		reply_scrolls[i].custom_minimum_size.y = height
		if replies[i].get_theme_font_size("font_size") != font_size:
			replies[i].add_theme_font_size_override("font_size", font_size)


func _records() -> Dictionary:
	return data.get("records", {}).get(exp.id, {})


func _experiment_index(id: String) -> int:
	for i in range(data.experiments.size()):
		if data.experiments[i].id == id:
			return i
	return -1


func _experiment_name(experiment: Dictionary) -> String:
	if experiment.get("id") == "STORY":
		return "Жизнь Романа"
	if experiment.get("fork") is Dictionary:
		return _story_fork_title(experiment.fork)
	return str(experiment.get("name", experiment.id))


func _story_fork_title(fork: Dictionary) -> String:
	var action := str(fork.get("action", ""))
	var label := str(STORY_CHOICES.get(action, action))
	return "%s · E%03d · %s" % [fork.get("base_arm", ""), int(fork.get("step", 0)), label]


func _open_story() -> void:
	var index := _experiment_index("STORY")
	if index >= 0:
		sidebar.show()
		if together:
			_toggle_pair()
		_select_experiment(index, "Событие")


func _select_experiment(index: int, preferred_tab := "") -> bool:
	var previous_tab := preferred_tab
	if previous_tab.is_empty() and not exp.is_empty():
		previous_tab = panel_tabs[tab].text
	exp_select.select(index)
	exp = data.experiments[index]
	_size_source_menu()
	exp_select.tooltip_text = "Протокол и источник записи · " + _experiment_name(exp)
	var diagnostics_only: bool = exp.get("diagnostics_only") == true
	local_coverage = bool(local_default_views.get(exp.id, exp.get("protocol_version") == "local-pilot-v1.1" or diagnostics_only))
	story_error = ""
	story_explanation.clear()
	seed_select.visible = exp.get("origin") != "story"
	story_entry.disabled = exp.get("id") == "STORY"
	var tabs := ["Событие", "Шкала", "Карта", "Память"] if exp.get("origin") == "story" else ["Карта", "График", "P-01", "Память"]
	tab = tabs.find(previous_tab)
	if diagnostics_only and preferred_tab.is_empty():
		tab = 1
	elif tab < 0:
		tab = 1 if exp.get("protocol_version") == "local-pilot-v1.1" else 0
	for i in range(panel_tabs.size()):
		panel_tabs[i].text = tabs[i]
	seed_select.clear()
	for key in _records():
		seed_select.add_item(str(key))
	if seed_select.item_count == 0:
		return false
	var chosen := 0
	var preferred := str(int(exp.get("default_seed", -1)))
	for i in range(seed_select.item_count):
		if seed_select.get_item_text(i) == preferred:
			chosen = i
	var pair: Array = exp.get("default_pair", ["A", "B"])
	arm = str(pair[0])
	other_arm = str(pair[1])
	var ok := _select_seed(chosen)
	if ok and not together and (exp.has("fork") or (exp.get("origin") == "ollama" and _has_comparable_pair())):
		_toggle_pair()
	return ok


func _select_seed(index: int) -> bool:
	seed_select.select(index)
	seed = int(seed_select.get_item_text(index))
	record = _records()[str(seed)]
	lookup.clear()
	for ep in exp.get("episodes", []):
		if int(ep.seed) == seed:
			lookup[_episode_key(str(ep.arm), int(ep.step) - 1)] = ep
	n_steps = int(record.branches.A.size() / 2.0)
	if n_steps < 1:
		return false
	for view in views:
		if not view.set_record(record):
			return false
	arm_select.clear()
	other_select.clear()
	for id in ARMS:
		if record.branches.has(id):
			arm_select.add_item(id)
			other_select.add_item(id)
	if not record.branches.has(arm):
		arm = "A"
	if not record.branches.has(other_arm) or other_arm == arm:
		other_arm = "B" if arm != "B" else "A"
	_select_text(arm_select, arm)
	_select_text(other_select, other_arm)
	scrubber.max_value = n_steps - 1
	_clear_actor_focus()
	case_relation_index = -1
	_seek(int(exp.get("default_step", 1)) - 1 if seed == int(exp.get("default_seed", -1)) else 0)
	return true


func _select_text(b: OptionButton, text: String) -> void:
	for i in range(b.item_count):
		if b.get_item_text(i) == text:
			b.select(i)
			return


func _episode_key(branch: String, at: int) -> String:
	return "%s:%d" % [branch, at]


func _episode(branch: String, at: int) -> Dictionary:
	return lookup.get(_episode_key(branch, at), {})


func _select_arm(index: int) -> void:
	var previous := arm
	arm = arm_select.get_item_text(index)
	if arm == other_arm:
		other_arm = previous
		_select_text(other_select, other_arm)
	_update()


func _select_other(index: int) -> void:
	var previous := other_arm
	other_arm = other_select.get_item_text(index)
	if other_arm == arm:
		arm = previous
		_select_text(arm_select, arm)
	_update()


func _toggle_pair() -> void:
	together = not together
	right.visible = together
	other_select.visible = together
	camera_lock.visible = together
	reply_cards[1].visible = together
	_update()


func _toggle_criterion() -> void:
	use_text = not use_text
	_update()


func _first_difference() -> int:
	var field := "response_text" if use_text else "action"
	for i in range(n_steps):
		var a := _episode(arm, i)
		var b := _episode(other_arm, i)
		if a.get("valid") == true and b.get("valid") == true and a.get("event_id") == b.get("event_id"):
			if a.get(field) != b.get(field):
				return i
	return -1


func _jump_difference() -> void:
	var found := _first_difference()
	if found >= 0:
		_seek(found)


func _seek(at: int, stop := true) -> void:
	story_explanation.clear()
	var previous := step
	step = clampi(at, 0, maxi(0, n_steps - 1))
	if step != previous:
		case_relation_index = -1
	reached_end = false
	event_phase = false
	paused_offset = -1.0
	if stop:
		playing = false
		elapsed = 0.0
	scrubber.set_value_no_signal(step)
	_update()
	if stop and step != previous:
		_queue_timeline_reveal()


func _seek_delta(delta: int) -> void:
	_seek(step + delta)


func _seek_frame(frame: int) -> void:
	_seek(int(frame / 2.0))


func _toggle_play() -> void:
	if playing:
		_pause_here()
	else:
		if not _can_play_turn(step):
			_update_play()
			return
		if reached_end:
			_seek(0)
		if not _can_play_turn(step):
			_update_play()
			return
		playing = true
		event_phase = false
		paused_offset = -1.0
		story_explanation.clear()
	_update()


func _pause_here() -> void:
	if playing:
		paused_offset = clampf(elapsed / EPISODE_SECONDS, 0.0, 0.99)
		playing = false


func _toggle_phase() -> void:
	event_phase = not _is_event_phase()
	playing = false
	reached_end = false
	paused_offset = -1.0
	elapsed = 0.0
	if event_phase:
		story_explanation.clear()
	_update()


func _change_speed() -> void:
	speed = 2.0 if speed == 1.0 else (0.5 if speed == 2.0 else 1.0)
	speed_button.text = "%s×" % str(speed)


func _tick() -> void:
	if not playing:
		return
	elapsed += root.get_process_delta_time() * speed
	if elapsed >= EPISODE_SECONDS:
		elapsed -= EPISODE_SECONDS
		if step < n_steps - 1 and _can_play_turn(step + 1):
			_seek(step + 1, false)
		else:
			playing = false
			reached_end = step == n_steps - 1
			elapsed = 0.0
			paused_offset = -1.0
			_update()
	if playing:
		views[0].show_phase(step, elapsed / EPISODE_SECONDS)
		if together:
			views[1].show_phase(step, elapsed / EPISODE_SECONDS)
		var current_phase := _is_event_phase()
		if current_phase != painted_event:
			_paint_phase(current_phase)
			if exp.get("origin") == "story" and tab != 1:
				_refresh_panel()


func _update_play() -> void:
	var restart := reached_end and n_steps > 1
	play_button.text = "Пауза" if playing else ("С начала" if restart else "Пуск")
	play_button.set_pressed_no_signal(playing)
	play_button.disabled = not (playing or _can_play_turn(step))
	if play_button.disabled:
		play_button.tooltip_text = "Нет принятой записи на этом шаге. Перейдите к валидной клетке."
	else:
		play_button.tooltip_text = "Запись закончилась. Начать с первого хода." if restart else ""


func _can_play_turn(at: int) -> bool:
	if exp.get("origin") != "ollama":
		return true
	return _episode(arm, at).get("valid") == true and (not together or _episode(other_arm, at).get("valid") == true)


func _focus(role: int, side := 0) -> void:
	focus = role
	focus_side = side
	focused_actor = views[side].room.display_role(role) if exp.get("origin") == "story" else ""
	_pause_here()
	if not sidebar.visible:
		sidebar.show()
	tab = 2 if exp.get("origin") == "story" else 0
	_update()


func _clear_actor_focus() -> void:
	focus = -1
	focus_side = 0
	focused_actor = ""


func _toggle_camera() -> void:
	var preset := Vector3(0.155, 0.54, 1.0) if views[0].room.pitch > 1.3 else Vector3(0.0, 1.535, 1.0)
	if free_camera and not together:
		views[0].set_camera(preset.x, preset.y, preset.z)
	else:
		_set_camera(preset.x, preset.y, preset.z)


func _set_camera(yaw: float, pitch: float, zoom: float) -> void:
	for view in views:
		view.set_camera(yaw, pitch, zoom)


func _move_camera(yaw: float, pitch: float, zoom: float, viewport_index: int) -> void:
	# Hiding a room only changes the layout, not its independent viewpoint.
	if free_camera:
		views[viewport_index].set_camera(yaw, pitch, zoom)
	else:
		_set_camera(yaw, pitch, zoom)


func _toggle_camera_link() -> void:
	free_camera = not free_camera
	camera_lock.text = "Свободны" if free_camera else "Связаны"
	camera_lock.tooltip_text = "Орбита и масштаб независимы" if free_camera else "Орбита и масштаб действуют на обе комнаты"
	if not free_camera:
		var room = views[0].room
		_set_camera(room.yaw, room.pitch, room.zoom)


func _toggle_sidebar() -> void:
	sidebar.visible = not sidebar.visible
	sidebar_button.set_pressed_no_signal(sidebar.visible)


func _set_tab(index: int) -> void:
	tab = index
	story_explanation.clear()
	sidebar.show()
	_refresh_panel(false)


func _is_fullscreen() -> bool:
	return root.mode in [Window.MODE_FULLSCREEN, Window.MODE_EXCLUSIVE_FULLSCREEN]


func _toggle_fullscreen() -> void:
	if _is_fullscreen():
		root.mode = window_mode_before_fullscreen
	else:
		window_mode_before_fullscreen = root.mode
		root.mode = Window.MODE_FULLSCREEN


func _key(event: InputEvent) -> void:
	if not event is InputEventKey or not event.pressed or event.echo:
		return
	if root.gui_get_focus_owner() is LineEdit and event.keycode not in [KEY_F11, KEY_ESCAPE]:
		return
	match event.keycode:
		KEY_LEFT: _seek_delta(-1)
		KEY_RIGHT: _seek_delta(1)
		KEY_SPACE: _toggle_play()
		KEY_D: _jump_difference()
		KEY_T: _toggle_camera()
		KEY_F11: _toggle_fullscreen()
		KEY_ESCAPE:
			if not _is_fullscreen():
				return
			_toggle_fullscreen()
		KEY_H:
			hud_visible = not hud_visible
			head.visible = hud_visible
			footer.visible = hud_visible
			sidebar.visible = hud_visible
			for view in views:
				view.chrome = hud_visible
				view._update_tags()
			for badge in scene_badges:
				badge.visible = hud_visible
		KEY_A, KEY_B, KEY_C:
			var id := OS.get_keycode_string(event.keycode)
			if record.branches.has(id):
				_select_text(arm_select, id)
				_select_arm(arm_select.selected)
		_: return
	root.set_input_as_handled()


func _update() -> void:
	if playing and not _can_play_turn(step):
		playing = false
		elapsed = 0.0
		paused_offset = -1.0
	views[0].show_step(arm, step, focus)
	views[1].show_step(other_arm, step, focus)
	# In the story the same scene slot can be reused by different people.
	if focus >= 0 and not focused_actor.is_empty():
		var source_room = views[focus_side if together else 0].room
		if source_room.display_role(focus) != focused_actor:
			_clear_actor_focus()
			views[0].show_step(arm, step, focus)
			views[1].show_step(other_arm, step, focus)
	if event_phase or playing or paused_offset >= 0:
		var phase := elapsed / EPISODE_SECONDS if playing else maxf(0.0, paused_offset)
		for view in views:
			view.show_phase(step, phase)
	scene_badges[0].text = _condition(arm)
	scene_badges[1].text = _condition(other_arm)
	var a := _episode(arm, step)
	var b := _episode(other_arm, step)
	var current := a if not a.is_empty() else b
	var source := str(exp.get("origin", "reference"))
	banner.text = "%s  ·  %s  ·  seed %d" % [_experiment_name(exp), _source(source), seed]
	if source == "ollama":
		banner.text += "  ·  %s" % _local_summary()
		if exp.get("diagnostics_only") == true:
			banner.text += "\nНет принятых ответов · только диагностика · отклонено: %d" % int(exp.get("invalid_calls", 0))
		if exp.get("protocol_version") == "local-pilot-v1.1" and exp.get("status") != "COMPLETE":
			banner.text += "  ·  Статус: %s" % str(exp.get("status", "неизвестен"))
	var local_warning := str(data.get("local_v11_warning", ""))
	if not local_warning.is_empty() and source == "reference":
		banner.text += "\nLOCAL-v1.1: " + local_warning
	var missing_ref: Array = data.get("reference_unavailable", [])
	if source != "story" and not missing_ref.is_empty():
		var unavailable := PackedStringArray()
		for i in range(mini(4, missing_ref.size())):
			unavailable.append(str(int(missing_ref[i])))
		var tail := " и ещё %d" % (missing_ref.size() - unavailable.size()) if missing_ref.size() > unavailable.size() else ""
		banner.text += "\nREF: отсутствуют или повреждены сцены %s%s" % [", ".join(unavailable), tail]
	var prompt: Variant = current.get("prompt_visible")
	event_scroll.scroll_vertical = 0
	event_line.text = "%s  %02d   /   %s" % ["Неделя" if source == "reference" else "Ход", step + 1, str(prompt) if prompt != null else "Ситуация отсутствует"]
	var split_prompt: bool = source == "story" and together and not a.is_empty() and not b.is_empty() \
		and a.get("event_id") == b.get("event_id") and a.get("prompt_visible") != b.get("prompt_visible")
	for i in range(side_prompts.size()):
		side_prompts[i].text = _story_prompt(a if i == 0 else b) if split_prompt else ""
		side_prompt_scrolls[i].visible = split_prompt
		side_prompt_scrolls[i].scroll_vertical = 0
	if source == "story":
		banner.text = "%s  ·  %s  ·  Позы условны" % [_experiment_name(exp), _source(source)]
		scene_badges[0].text = "%s  /  %s" % [a.get("location", ""), _condition(arm)]
		scene_badges[1].text = "%s  /  %s" % [b.get("location", ""), _condition(other_arm)]
		event_line.text = "%s  /  %s" % [current.get("event_id", ""),
			str(current.get("observation", "")) if split_prompt else _story_prompt(current)]
	_paint_phase(_is_event_phase())
	step_label.text = "%02d / %02d" % [step + 1, n_steps]
	criterion.text = "Текст" if use_text else "Действие"
	criterion.set_pressed_no_signal(use_text)
	pair_button.set_pressed_no_signal(together)
	var found := _first_difference()
	divergence.disabled = found < 0
	var comparable := _comparable_count()
	divergence.text = "К отличию" if found >= 0 else ("Совпали (%d/%d)" % [comparable, n_steps] if comparable > 0 else "Нет пары")
	divergence.tooltip_text = "Сопоставимы %d из %d событий: обе ветки имеют валидный ответ на то же событие" % [comparable, n_steps]
	_update_play()
	_refresh_panel()


func _story_prompt(ep: Dictionary) -> String:
	var speaker := str(ep.get("partner", ""))
	var prompt := str(ep.get("prompt_visible", ""))
	return prompt if speaker.is_empty() or prompt.begins_with(speaker + ":") else speaker + " · " + prompt


func _is_event_phase() -> bool:
	if not playing and paused_offset < 0:
		return event_phase
	var timing = views[0].room.TIMING
	var fraction := elapsed / EPISODE_SECONDS if playing else paused_offset
	return fraction * timing.BEAT < timing.POSE_BLEND


func _paint_phase(is_event: bool) -> void:
	painted_event = is_event
	_size_transcript(side_prompt_scrolls[0].visible, is_event)
	replies[0].text = "%s  /  Ситуация" % arm if is_event else _reply(arm, _episode(arm, step))
	replies[1].text = "%s  /  Ситуация" % other_arm if is_event else _reply(other_arm, _episode(other_arm, step))
	for scroll in reply_scrolls:
		scroll.scroll_vertical = 0
	phase_button.text = "Ситуация" if is_event else "Ответ"
	phase_button.set_pressed_no_signal(is_event)
	status.text = "Кадр %d / %d–%d   ·   H — HUD    Space — пуск    ← → — шаг    ПКМ — орбита    F11 — весь экран" % [step * 2 + (0 if is_event else 1), step * 2, step * 2 + 1]


func _has_comparable_pair() -> bool:
	return _comparable_count() > 0


func _comparable_count() -> int:
	var count := 0
	for i in range(n_steps):
		var a := _episode(arm, i)
		var b := _episode(other_arm, i)
		if a.get("valid") == true and b.get("valid") == true and a.get("event_id") == b.get("event_id"):
			count += 1
	return count


func _condition(branch: String) -> String:
	var names: Dictionary = exp.get("condition_labels", {})
	return "%s  ·  %s" % [branch, str(names[branch])] if names.has(branch) else str(ARM_TEXT[branch])


func _source(source: String) -> String:
	match source:
		"ollama": return "Локальный Qwen · запись"
		"reference": return "Синтетическая калибровка · без LLM"
		"story": return "Сценарий · симулятор, не Qwen"
		_: return "Тестовая запись · не эксперимент"


func _reply(branch: String, ep: Dictionary) -> String:
	if ep.get("valid") != true:
		var reason: Variant = ep.get("missing_reason")
		return "%s  /  Нет ответа: %s" % [branch, str(MISSING.get(reason, reason if reason != null else MISSING.not_recorded))]
	var label := _decision_label(ep)
	var heading := "%s  /  Роман" % branch
	return "%s\n%s" % [heading if label.is_empty() else heading + "   ·   " + label, ep.get("response_text", "")]


func _decision_label(ep: Dictionary) -> String:
	var code: Variant = ep.get("action")
	var action := String(code) if code is String else ""
	return str(ep.get("decision_label", ACTIONS.get(action, action)))


func _local_summary() -> String:
	var total: int = exp.get("seeds", []).size()
	var cap: Variant = exp.get("counters", {}).get("limit", 96)
	var used: Variant = exp.get("reserved")
	var calls := "%d/%d вызовов" % [int(used), int(cap)] if used != null and cap != null else "расход не подтверждён"
	return "%s  ·  %d/%d полных троек" % [calls, int(exp.get("complete_triplets", 0)), total]


func _story_panel() -> void:
	var canonical: Dictionary = data.experiments[_experiment_index("STORY")]
	var forks: Array = canonical.get("forks", [])
	var saved: OptionButton
	if not story_error.is_empty():
		_label(_card(panel_body, "fff4ef"), story_error, 14, INK, true)
	if not story_explanation.is_empty() and not _is_event_phase():
		LIFE.explain(self, story_explanation)
		return
	if not forks.is_empty():
		saved = _option(panel_body, "Открыть сохранённую ветку")
		saved.name = "StorySavedForks"
		saved.allow_reselect = true
		saved.add_item("Мои сохранённые варианты")
		saved.set_item_disabled(0, true)
		var current := -1
		for i in range(forks.size()):
			var fork: Dictionary = forks[i]
			saved.add_item(_story_fork_title(fork))
			saved.set_item_metadata(i + 1, fork.id)
			saved.set_item_tooltip(i + 1, "ID варианта: …" + str(fork.id).right(8))
			if fork.id == exp.id:
				current = i + 1
		saved.select(current)
		if current < 0:
			saved.text = "Мои сохранённые варианты"
		saved.item_selected.connect(func(i: int): _story_open(str(saved.get_item_metadata(i))))
	var warnings: Array = canonical.get("warnings", [])
	if not warnings.is_empty():
		var unavailable := _label(_card(panel_body, "fff4ef"),
			"Не удалось прочитать сохранения: %d. Файлы не изменены." % warnings.size(), 13, INK, true)
		unavailable.name = "StoryUnavailableSaves"
		unavailable.mouse_filter = Control.MOUSE_FILTER_PASS
		var details := PackedStringArray()
		for i in range(mini(warnings.size(), 5)):
			details.append(str(warnings[i]).left(240))
		if warnings.size() > details.size():
			details.append("Других недоступных файлов: %d" % (warnings.size() - details.size()))
		unavailable.tooltip_text = "\n".join(details)
	match tab:
		0: LIFE.event(self, _episode(arm, step), saved)
		1:
			LIFE.timeline(self)
			if story_search_open and saved != null:
				# Search results should precede unrelated saved variants in a short window.
				panel_body.move_child(saved, -1)
		2: _map(data.roman, false)
		3: LIFE.memory(self, _episode(arm, step))


func _story_result(result: Dictionary, failure := "Не удалось открыть историю") -> bool:
	if result.get("ok") != true:
		story_error = failure + ": " + str(result.get("error", "")).left(400)
		_refresh_panel(false)
		return false
	story_error = ""
	return true


func _story_fork(from_arm: String, at: int, action: String) -> void:
	_pause_here()
	_update_play()
	var result := story_bridge.commit_fork(from_arm, at, action)
	if _story_result(result, "Не удалось сохранить вариант"):
		_story_install(result)


func _story_open(id: String) -> void:
	var result := story_bridge.open_fork(id)
	if _story_result(result):
		_story_install(result)


func _story_install(result: Dictionary) -> void:
	var fork_exp: Dictionary = result.experiment
	var index := _experiment_index(str(fork_exp.id))
	if index < 0:
		index = data.experiments.size()
		data.experiments.append(fork_exp)
		exp_select.add_item(_experiment_name(fork_exp))
	data.records[fork_exp.id] = result.records
	var canonical: Dictionary = data.experiments[_experiment_index("STORY")]
	for item in canonical.get("forks", []):
		if item.id == fork_exp.id:
			_select_experiment(index, "Событие")
			_refresh_panel(false)
			return
	canonical.forks.append(fork_exp.fork)
	_select_experiment(index, "Событие")
	_refresh_panel(false)


func _story_return() -> void:
	var from_arm := str(exp.get("fork", {}).get("base_arm", "A"))
	var at := step
	_open_story()
	_select_text(arm_select, from_arm)
	_select_arm(arm_select.selected)
	_seek(at)


func _story_explain() -> void:
	if _is_event_phase():
		return
	_pause_here()
	_update_play()
	var result := story_bridge.explain(str(exp.id), step + 1)
	if _story_result(result):
		story_explanation = result
		_refresh_panel(false)


func _story_hide_explain() -> void:
	story_explanation.clear()
	_refresh_panel(false)


func _refresh_panel(keep_scroll := true) -> void:
	var position := panel_scroll.scroll_vertical if keep_scroll else 0
	var keep_relation_visible := keep_scroll and case_relation_index >= 0 and is_instance_valid(case_relation_detail) \
		and case_relation_detail.is_visible_in_tree() \
		and panel_scroll.get_global_rect().grow(1).encloses(case_relation_detail.get_global_rect())
	map_graph = null
	case_relation_detail = null
	for child in panel_body.get_children():
		panel_body.remove_child(child)
		child.queue_free()
	for i in range(panel_tabs.size()):
		panel_tabs[i].set_pressed_no_signal(i == tab)
	if exp.get("origin") == "story":
		_story_panel()
	else:
		match tab:
			0: _map(data.roman, false)
			1: _graphs()
			2: _published()
			3: _memory()
	panel_scroll.set_deferred("scroll_vertical", position)
	if keep_relation_visible and case_relation_detail != null:
		_reveal_map_detail(map_graph, case_relation_detail)
	sidebar_button.set_pressed_no_signal(sidebar.visible)


func _story_timeline_open() -> bool:
	return exp.get("origin") == "story" and tab == 1 and panel_scroll.is_visible_in_tree()


func _queue_timeline_reveal() -> void:
	if timeline_reveal_queued or not _story_timeline_open():
		return
	timeline_reveal_queued = true
	# The panel rebuild and the resize both lay out the grid and restore scroll asynchronously.
	await process_frame
	await process_frame
	timeline_reveal_queued = false
	if not _story_timeline_open():
		return
	var tile := panel_body.find_child("StoryEvent_E%03d" % (step + 1), true, false) as Button
	if tile != null:
		panel_scroll.ensure_control_visible(tile)


func _reveal_map_detail(graph: Control, detail: Control) -> void:
	# Wait for the wrapped description to be laid out before scrolling.
	await process_frame
	if is_instance_valid(detail) and detail.is_visible_in_tree() and map_graph == graph:
		panel_scroll.ensure_control_visible(detail)


func _map(card: Dictionary, published: bool) -> void:
	var name_text := str(card.get("alias" if published else "name", ""))
	_label(panel_body, "%s  /  %s" % [card.get("id", ""), name_text], 22, INK, true)
	if published:
		_label(panel_body, "Опубликованные сведения, не данные Романа. DOI %s\nСрез: %s" % [card.get("publication", ""), card.get("cut", "")], 13, MUTED, true)
	else:
		_label(panel_body, str(card.get("kind", "")), 13, MUTED, true)
		if focus >= 0:
			var side := focus_side if together else 0
			var selected_arm := arm if side == 0 else other_arm
			var view = views[side]
			var role: String = view.room.display_role(focus)
			var mood: String = view.room.figure_moods[focus] if focus < 3 else "наблюдает"
			if not role.is_empty():
				var ep := _episode(selected_arm, step)
				var detail := "%s · %s · условная поза: %s" % [selected_arm, role, mood]
				if focus == 1:
					if not _is_event_phase():
						if ep.get("valid") == true:
							var decision := _decision_label(ep)
							if not decision.is_empty():
								detail += "\nДействие: " + decision
							detail += "\n" + str(ep.get("response_text", ""))
						else:
							detail += "\n" + _reply(selected_arm, ep)
					var last := _episode(selected_arm, step - 1)
					if step > 0 and last.get("valid") == true:
						detail += "\nРанее в этой ветке: " + str(last.get("response_text", ""))
				elif focus == 0 or (focus == 2 and ep.get("partner_id") == "guide"):
					detail += "\n" + str(ep.get("prompt_visible", ""))
				_label(_card(panel_body, "edf4ff"), detail, 14, INK, true).name = "FocusedActorDetail"
	_label(panel_body, "Узлы и отношения", 17, INK)
	var names: Dictionary = {}
	for item in card.get("nodes", []):
		names[item[0]] = item[1]
	var graph := RELATIONS.new()
	graph.nodes = card.get("nodes", [])
	graph.edges = card.get("edges", [])
	map_graph = graph
	panel_body.add_child(graph)
	var detail := _label(_card(panel_body, "f2f6fe"), "Выбери связь, чтобы увидеть описание.", 14, INK, true)
	if not published:
		case_relation_detail = detail
	var show_edge := func(i: int):
		var edge: Array = graph.edges[i]
		var title_text := "%s  →  %s" % [names.get(edge[0], edge[0]), names.get(edge[1], edge[1])]
		var meta := "\nСтатус: %s · %s\nИсточник: DOI %s" % [edge[3], edge[4], card.get("publication", "")] if published else "\nИсточник: авторская карта R-01; не наблюдение."
		detail.text = title_text + "\n" + str(edge[2]) + meta
		graph.selected = i
		graph.queue_redraw()
	var select_edge := func(i: int):
		if not published:
			case_relation_index = i
		show_edge.call(i)
		_reveal_map_detail(graph, detail)
	graph.picked.connect(select_edge)
	var has_case_pick := not published and case_relation_index >= 0 and case_relation_index < graph.edges.size()
	if has_case_pick:
		show_edge.call(case_relation_index)
	if not published and exp.get("origin") == "story":
		var map_arm := other_arm if focus_side == 1 and focus >= 0 and together else arm
		var ep := _episode(map_arm, step)
		if not has_case_pick:
			var case_node: Variant = {"mother": "m", "colleague": "w", "guide": "t"}.get(ep.get("partner_id"))
			for i in range(graph.edges.size()):
				if graph.edges[i][0] == case_node and graph.edges[i][1] == "r":
					show_edge.call(i)
					break
		LIFE.relation_context(self, map_arm, ep)
	if not published:
		_label(panel_body, str(card.get("profile", "")), 14, INK, true)
		_label(panel_body, "Цель: " + str(card.get("goal", "")), 14, BLUE, true)
	for i in range(graph.edges.size()):
		var edge: Array = graph.edges[i]
		_button(panel_body, "%s  →  %s" % [names.get(edge[0], edge[0]), names.get(edge[1], edge[1])], select_edge.bind(i))
	if published:
		_label(panel_body, "Неизвестно: " + "; ".join(card.get("unknowns", [])), 13, MUTED, true)


func _graphs() -> void:
	var source := str(exp.get("origin", "reference"))
	var compact_ref := source == "reference" and _compact_layout()
	var ref_n: Variant = exp.get("metrics", {}).get("eval_n") if source == "reference" else null
	var has_ref_n: bool = (ref_n is int or ref_n is float) and ref_n > 0 and ref_n == floor(ref_n)
	var ref_context := "%d сценариев REF · отдельно от выбранного seed" % int(ref_n) if has_ref_n \
		else "REF · агрегат калибровки, отдельно от выбранного seed"
	var graph_title := "Ключ · %d сценариев" % int(ref_n) if compact_ref and has_ref_n else "Совпадение с ключом"
	if source == "ollama" and local_coverage:
		graph_title = "Покрытие ответов"
	_label(panel_body, graph_title, 21, INK, true).name = "GraphTitle"
	if source == "ollama":
		var selector := _row(panel_body, 5)
		var coverage_button := _button(selector, "Покрытие", _set_local_coverage.bind(true), true)
		var plot_button := _button(selector, "Кривые", _set_local_coverage.bind(false), true)
		coverage_button.set_pressed_no_signal(local_coverage)
		plot_button.set_pressed_no_signal(not local_coverage)
		if local_coverage:
			var coverage := COVERAGE.new()
			panel_body.add_child(coverage)
			coverage.show_coverage(exp, seed, step, arm, other_arm if together else "", _compact_layout())
			coverage.picked.connect(_coverage_pick)
		var delta: Variant = exp.get("delta_ba")
		var valid_calls := int(exp.get("valid_calls", 0))
		_label(panel_body, "B−A: %s" % ["не оценено (нет полных троек)" if delta == null else "%+.1f п.п. · ходы 5–8" % float(delta)], 14, BLUE, true)
		_label(panel_body, "%d валидных ходов · %d отклонённых вызовов" % [valid_calls, int(exp.get("invalid_calls", 0))], 13, MUTED, true)
		if exp.get("unlogged_calls") != null and int(exp.unlogged_calls) > 0:
			_label(panel_body, "Резервов без подтверждённой строки: %d" % int(exp.unlogged_calls), 13, MUTED, true)
		for warning in exp.get("warnings", []):
			_label(panel_body, str(warning), 13, MUTED, true)
		if local_coverage:
			_local_provenance(_episode(arm, step))
			return
		_label(panel_body, "Только полные тройки. Коды действий, не оценка пользы.", 13, MUTED, true)
	elif source == "reference":
		if not compact_ref:
			_label(panel_body, ref_context, 13, MUTED, true).name = "RefGraphContext"
	else:
		_label(panel_body, "Тестовая запись · экспериментальных метрик нет", 13, MUTED, true)
	var points: Dictionary = exp.get("weekly", {})
	var labels: Array = range(1, n_steps + 1)
	var plot := PLOT.new()
	panel_body.add_child(plot)
	plot.inline_legend = source == "reference" or _compact_layout()
	if _compact_layout():
		# Keep the interactive plot ahead of details so all ticks can be used without scrolling.
		plot.custom_minimum_size.y = 110 if compact_ref else 126
		panel_body.move_child(plot, 2 if source == "ollama" else 1)
	plot.show_series(points, labels, step)
	plot.picked.connect(func(i: int): _seek_frame(i * 2))
	if source == "reference":
		var title := "Выбранная неделя  ·  %s ↔ %s" % [arm, other_arm]
		if not compact_ref:
			_label(panel_body, title, 13, MUTED, true)
		_graph_row(step).tooltip_text = title
		if compact_ref:
			_label(panel_body, ref_context, 13, MUTED, true).name = "RefGraphContext"
	for id in ARMS:
		if points.has(id):
			_label(panel_body, _condition(id), 13, PLOT.COLORS[id])
	if source == "ollama":
		_local_examples()
	elif source == "reference" and not together:
		_label(panel_body, _reply(arm, _episode(arm, step)) + "\n\n" + _reply(other_arm, _episode(other_arm, step)), 13, MUTED, true)
	var heading := "Другие недели" if source == "reference" else "Реплики одного события  ·  %s ↔ %s" % [arm, other_arm]
	_label(panel_body, heading, 15, INK, true)
	for i in range(n_steps):
		if source != "reference" or i != step:
			_graph_row(i)


func _graph_row(i: int) -> Button:
	var a := _episode(arm, i)
	var b := _episode(other_arm, i)
	var frame := int(a.get("frame_from", b.get("frame_from", i * 2)))
	var text := "%02d · %s / %s" % [i + 1, _action_marker(a), _action_marker(b)]
	var row := _button(panel_body, text, _pick_graph_row.bind(frame), true)
	row.set_pressed_no_signal(i == step)
	if i == step and exp.get("origin") != "reference":
		_label(panel_body, _reply(arm, a) + "\n\n" + _reply(other_arm, b), 13, MUTED, true)
	return row


func _pick_graph_row(frame: int) -> void:
	# The REF list can be scrolled far below the selected row and the plot.
	if exp.get("origin") == "reference":
		panel_scroll.scroll_vertical = 0
	_seek_frame(frame)


func _set_local_coverage(visible: bool) -> void:
	local_coverage = visible
	local_default_views[exp.id] = visible
	_refresh_panel(false)


func _local_provenance(ep: Dictionary) -> void:
	if ep.is_empty():
		return
	var lines := PackedStringArray()
	lines.append("Ход %02d · %s · %s" % [int(ep.get("step", 0)), ep.get("arm", ""), ep.get("partner", "—")])
	var ref: Variant = ep.get("attempt_ref")
	if ref is String:
		lines.append("Локальная запись: " + ref)
	var request: Variant = ep.get("request_sha")
	if request is String:
		lines.append("SHA-256 запроса: " + request.left(12) + "…")
	if ep.get("valid") == true:
		var phase := "практика" if int(ep.get("step", 1)) <= 4 else "проверка"
		lines.append("%s · код %s" % [phase.capitalize(), str(ep.get("action", "—"))])
		if int(ep.get("step", 1)) > 4 and ep.get("match") != null:
			lines.append("Ключ: %s · %s" % [str(ep.get("key_after_response", "")),
				"совпал" if int(ep.get("match")) == 1 else "не совпал"])
	else:
		lines.append("Нет принятого ответа · %s" % str(ep.get("missing_reason", "")))
	_label(_card(panel_body, "f2f6fe"), "\n".join(lines), 13, MUTED, true)


func _local_examples() -> void:
	var examples: Dictionary = exp.get("comparison_examples", {})
	if examples.is_empty():
		return
	_label(panel_body, "Примеры на ходах 5–8 · A / B", 15, INK, true)
	var names := {
		"only_a": "Код совпал только в A",
		"only_b": "Код совпал только в B",
		"both_match": "Оба кода совпали",
		"neither_match": "Оба кода не совпали",
		"same_action": "Одно действие, разные реплики",
	}
	for type in names:
		if not examples.has(type):
			_label(panel_body, "%s — нет примера" % names[type], 12, MUTED, true)
			continue
		var example: Dictionary = examples[type]
		_button(panel_body, str(names[type]), _open_local_example.bind(int(example.seed), int(example.step) - 1))


func _open_local_example(key: int, index: int) -> void:
	for i in range(seed_select.item_count):
		if seed_select.get_item_text(i) == str(key):
			if seed != key:
				_select_seed(i)
			arm = "A"
			other_arm = "B"
			_select_text(arm_select, arm)
			_select_text(other_select, other_arm)
			if not together:
				_toggle_pair()
			_seek(index)
			panel_scroll.set_deferred("scroll_vertical", 0)
			return


func _coverage_pick(at: int, branch: String) -> void:
	if branch != arm:
		if branch == other_arm:
			other_arm = arm
		arm = branch
		_select_text(arm_select, arm)
		_select_text(other_select, other_arm)
	_seek_frame(at * 2)


func _action_marker(ep: Dictionary) -> String:
	var action := str(ep.get("action", ""))
	return str(ACTIONS.get(action, action)) if ep.get("valid") == true else "—"


func _published() -> void:
	var obs: Dictionary = data.observed
	_label(panel_body, "P-01 · публикация", 21, INK, true)
	_label(panel_body, str(obs.get("source", "")), 13, MUTED, true)
	_button(panel_body, "Карта сведений P-01" if not document_card else "Опубликованные точки", func():
		document_card = not document_card
		_refresh_panel()
	)
	if document_card:
		_map(data.published, true)
		return
	for row in obs.get("series", []):
		_label(panel_body, str(row[0]), 14, INK, true)
		var point_chart := PLOT.new()
		panel_body.add_child(point_chart)
		point_chart.show_series({"P": row[1]}, ["Старт", "3-й год", "4-й год"], -1, false)
	_label(panel_body, "; ".join(obs.get("times", [])), 13, MUTED, true)
	_label(panel_body, str(obs.get("limits", "")), 13, MUTED, true)


func _memory() -> void:
	_label(panel_body, "Память  /  " + arm, 21, INK, true)
	_label(panel_body, "Ход %02d · только выбранная ветка" % (step + 1), 13, MUTED, true)
	var ep := _episode(arm, step)
	var refs: Array = ep.get("memory_refs", [])
	if not refs.is_empty():
		_label(panel_body, "Активные элементы модели: " + ", ".join(refs), 14, INK, true)
	var note: Variant = ep.get("note")
	if note is String and not note.strip_edges().is_empty():
		_label(panel_body, "Заметка на этом ходе: " + note, 14, INK, true)
	if exp.get("origin") == "ollama":
		var any := false
		for i in range(step - 1, maxi(-1, step - 5), -1):
			var prior := _episode(arm, i)
			if prior.get("valid") == true:
				any = true
				var item := "%02d · %s\n%s" % [i + 1, prior.get("prompt_visible", ""), prior.get("response_text", "")]
				var prior_note: Variant = prior.get("note")
				if prior_note is String and not prior_note.strip_edges().is_empty():
					item += "\n" + prior_note
				_label(_card(panel_body), item, 13, INK, true)
		if not any:
			_label(panel_body, "Нет предыдущих валидных реплик.", 14, MUTED, true)
	elif refs.is_empty():
		_label(panel_body, "На этом ходе активные элементы не отмечены.", 14, MUTED, true)


func _verify() -> void:
	var first := seed
	var exp_id := str(exp.id)
	if n_steps > 1:
		_seek_frame(2)
		if not together:
			_toggle_pair()
		if step != 1 or views[0].room.step_index() != 1 or views[1].room.step_index() != 1 or views[0].room.branch == views[1].room.branch:
			push_error("PF4 lab: не синхронизированы запись, кадр или ветки")
			quit(3)
			return
		_set_tab(1)
		_set_tab(2)
		_set_tab(3)
		_set_tab(0)
	print("PF4_LAB_OK " + JSON.stringify({"experiment": exp_id, "seed": first, "step": step + 1, "frame_from": step * 2, "branches": record.branches.keys(), "roman": data.roman.get("name", "")}))
	quit()


func _capture() -> void:
	# Exercise the exact same selectors and view as the interactive launch.
	var size_name := "%dx%d" % [root.size.x, root.size.y]
	var target := str(options["capture-dir"])
	var metadata: Array = []
	var ref_index := -1
	var local_index := -1
	for i in range(data.experiments.size()):
		if data.experiments[i].origin == "reference":
			ref_index = i
		if data.experiments[i].origin == "ollama" and (local_index < 0 or data.experiments[i].get("protocol_version") == "local-pilot-v1.1"):
			local_index = i
	for mode in ["overview", "comparison", "map", "graph", "local", "local-plot", "local-seed2", "published",
			"ref13-a", "ref13-b", "ref13-dual", "ref13-map", "ref14-dual",
			"life-home", "life-fork", "life-consequence", "life-memory", "life-timeline"]:
		if mode.begins_with("life-"):
			if _experiment_index("STORY") < 0:
				continue
			match mode:
				"life-home":
					_open_story()
					_seek(1)
				"life-fork":
					_story_fork("A", 2, "agree")
					if not exp.has("fork"):
						push_error("Не удалось сохранить развилку для снимка: " + story_error)
						quit(4)
						return
				"life-consequence":
					_seek(3)
				"life-memory":
					_seek(4)
					_set_tab(3)
				"life-timeline":
					_set_tab(1)
		elif mode.begins_with("local"):
			if local_index < 0:
				continue
			_select_experiment(local_index)
			local_coverage = mode != "local-plot"
		elif ref_index >= 0:
			_select_experiment(ref_index)
		elif mode.begins_with("ref"):
			continue
		if not mode.begins_with("life-"):
			if together:
				_toggle_pair()
			sidebar.visible = mode != "comparison"
			_set_tab(2 if mode == "published" else (1 if mode == "graph" or mode.begins_with("local") or mode.begins_with("ref") else 0))
		if mode in ["overview", "comparison"]:
			sidebar.hide()
			sidebar_button.set_pressed_no_signal(false)
		if mode == "comparison":
			_toggle_pair()
			_jump_difference()
			sidebar_button.set_pressed_no_signal(false)
		if mode == "map" and map_graph != null:
			map_graph.picked.emit(0)
		if mode.begins_with("local"):
			_toggle_pair()
			if mode == "local-plot":
				_seek(5)
			if mode == "local-seed2" and seed_select.item_count > 1:
				_select_seed(1)
				_coverage_pick(7, "B")
		if mode.begins_with("ref"):
			if n_steps < 14:
				continue
			if mode.ends_with("-b"):
				_select_text(arm_select, "B")
				_select_arm(arm_select.selected)
			if mode.ends_with("-dual"):
				_toggle_pair()
			_seek_frame(26 if mode.begins_with("ref14") else 24)
			if mode == "ref13-map":
				_toggle_pair()
				_set_tab(0)
				if map_graph != null:
					map_graph.picked.emit(0)
		for i in range(5):
			await process_frame
		await RenderingServer.frame_post_draw
		var path := target.path_join("%s-%s.png" % [size_name, mode])
		if root.get_texture().get_image().save_png(path) != OK:
			push_error("Не удалось сохранить " + path)
			quit(4)
			return
		var layout := [views[0].label_layout()]
		if together:
			layout.append(views[1].label_layout())
		var active_arms := [arm, other_arm] if together else [arm]
		var seen := []
		for i in range(active_arms.size()):
			var room = views[i].room
			var roman: Node3D = room.people[1].root
			var ep := _episode(active_arms[i], step)
			seen.append({"arm": active_arms[i], "reply": ep.get("response_text"),
				"event_id": ep.get("event_id"), "pose": [roman.position.x, roman.position.z, roman.rotation_degrees.y],
				"record_id": ep.get("record_id"), "agreement": room.agreement_place,
				"roles": room.scene_roles, "attempt_ref": ep.get("attempt_ref"), "request_sha": ep.get("request_sha")})
		var panel_source: Variant = "P-01" if mode == "published" else ("R-01" if mode in ["map", "ref13-map"] else null)
		metadata.append({"file": path.get_file(), "experiment": exp.id, "origin": exp.origin, "seed": seed, "step": step + 1, "frame_from": step * 2, "frame_to": step * 2 + 1, "arms": active_arms, "mode": mode, "label_layout": layout, "panel_source": panel_source, "views": seen, "lab_data_sha256": FileAccess.get_sha256(str(options["lab-data"]))})
	var file := FileAccess.open(target.path_join("frames-%s.json" % size_name), FileAccess.WRITE)
	if file == null:
		quit(4)
		return
	file.store_string(JSON.stringify(metadata, "  ") + "\n")
	file.close()
	print("PF4_CAPTURE_OK " + size_name)
	quit()


func _measure() -> void:
	for i in range(data.experiments.size()):
		if data.experiments[i].origin == "reference":
			_select_experiment(i)
			break
	if not together:
		_toggle_pair()
	_change_speed()
	_toggle_play()
	await create_timer(5.0).timeout
	var durations: Array[float] = []
	var previous := Time.get_ticks_usec()
	var until := previous + 30000000
	while Time.get_ticks_usec() < until:
		await RenderingServer.frame_post_draw
		var now := Time.get_ticks_usec()
		durations.append(float(now - previous) / 1000)
		previous = now
		if not playing:
			_toggle_play()
	durations.sort()
	var file := FileAccess.open(str(options["perf-out"]), FileAccess.WRITE)
	if file == null or durations.is_empty():
		quit(4)
		return
	var mid := durations[floori(durations.size() / 2.0)]
	var p95 := durations[ceili(durations.size() * 0.95) - 1]
	var missed := durations.filter(func(ms: float): return ms > 1000.0 / 60.0 + 1.0).size()
	var report := {"mode": "dual displayed playback (2×)", "experiment": exp.id, "seed": seed, "width": root.size.x, "height": root.size.y, "warmup_s": 5, "duration_s": 30, "frames": durations.size(), "median_fps": 1000 / mid, "p95_frame_ms": p95, "frames_over_17_67_ms": missed}
	file.store_string(JSON.stringify(report, "  ") + "\n")
	file.close()
	print("PF4_PERF " + JSON.stringify(report))
	quit()
