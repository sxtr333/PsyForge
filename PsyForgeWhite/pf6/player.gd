extends Control
## Silent PF6 observation player: timeline, transcript, 3D stage.

const STAGE := preload("res://pf6/stage.gd")

signal finished
signal exited

const SPEEDS := [1.0, 2.0, 5.0, 10.0]
const ACTOR_NAME := {
	"guide": "Ведущая",
	"client": "Энди",
	"representative": "Заместитель",
	"outside": "Участник (вне встречи)",
	"world": "Ситуация",
	"system": "Запись",
}
const WAVE_TITLE := {
	0: "Общая проверка T0",
	1: "Встреча 1",
	2: "Встреча 2",
	3: "Встреча 3",
	4: "Отложенная проверка T4",
}

var _protocol: Dictionary = {}
var _branch: Dictionary = {}
var _events: Array = []
var _frames: Array = []
var _index := 0
var _playing := false
var _speed_idx := 0
var _elapsed := 0.0
var _saved_pos := 0

var _stage: Control
var _title: Label
var _subtitle: Label
var _speaker: Label
var _card: PanelContainer
var _card_text: Label
var _card_timer := 0.0
var _scrub: HSlider
var _play_btn: Button
var _speed_btn: Button
var _step_back: Button
var _step_fwd: Button
var _time_label: Label
var _transcript: ItemList
var _status: Label

func _ready() -> void:
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	focus_mode = Control.FOCUS_ALL
	_build()


func load_branch(protocol: Dictionary, branch: Dictionary) -> void:
	_protocol = protocol
	_branch = branch
	_events = branch.get("events", [])
	_build_frames()
	_index = 0
	_playing = false
	_elapsed = 0.0
	_stage.set_request(str(branch.get("request", "")))
	_stage.reset_branch(str(branch.get("arm", "S")))
	_title.text = _branch_title()
	_refresh_transcript()
	_apply_index(0, true)
	_update_controls()


func resume_at(index: int) -> void:
	_index = clampi(index, 0, maxi(_frames.size() - 1, 0))
	_playing = false
	_apply_index(_index, true)
	_update_controls()


func _branch_title() -> String:
	var arm := str(_branch.get("arm", ""))
	var method := str(_protocol.get("methods", {}).get(arm, {}).get("name", arm))
	var seed_txt := "?"
	if _branch.get("seed") != null:
		seed_txt = str(int(_branch.get("seed")))
	return "%s · seed %s · %s" % [_protocol.get("display", "Энди"), seed_txt, method]


func _build_frames() -> void:
	_frames.clear()
	var last_wave := -1
	for event in _events:
		if not event is Dictionary:
			continue
		var wave := int(event.get("wave", 0))
		if wave != last_wave and last_wave >= 0:
			_frames.append({"kind": "card", "wave": wave, "title": WAVE_TITLE.get(wave, "Этап %d" % wave)})
		last_wave = wave
		_frames.append({"kind": "event", "event": event, "arm": str(_branch.get("arm", "S"))})
	if _frames.is_empty():
		_frames.append({"kind": "card", "wave": 0, "title": "Нет событий в записи"})


func _build() -> void:
	_stage = STAGE.new()
	_stage.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(_stage)

	var veil := PanelContainer.new()
	veil.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	veil.offset_top = -168
	veil.offset_bottom = 0
	add_child(veil)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 6)
	veil.add_child(column)

	_title = _label(15, Color("#4b6460"))
	column.add_child(_title)
	_speaker = _label(18)
	column.add_child(_speaker)
	_subtitle = _label(22)
	_subtitle.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_subtitle)

	_card = _chip()
	_card.visible = false
	column.add_child(_card)
	_card_text = _label(16)
	_card.add_child(_card_text)

	var controls := HBoxContainer.new()
	column.add_child(controls)
	controls.add_child(_btn("← К карте", func() -> void: exited.emit()))
	_step_back = _btn("◀", _step.bind(-1))
	controls.add_child(_step_back)
	_play_btn = _btn("Смотреть", _toggle_play)
	controls.add_child(_play_btn)
	_step_fwd = _btn("▶", _step.bind(1))
	controls.add_child(_step_fwd)
	_speed_btn = _btn("×1", _cycle_speed)
	controls.add_child(_speed_btn)
	_scrub = HSlider.new()
	_scrub.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_scrub.min_value = 0
	_scrub.step = 1
	_scrub.value_changed.connect(_on_scrub)
	controls.add_child(_scrub)
	_time_label = _label(13)
	controls.add_child(_time_label)

	_transcript = ItemList.new()
	_transcript.custom_minimum_size = Vector2(0, 72)
	_transcript.item_selected.connect(_on_transcript_pick)
	column.add_child(_transcript)
	_status = _label(13, Color("#4b6460"))
	column.add_child(_status)


func _process(delta: float) -> void:
	if not _playing or _frames.is_empty():
		return
	if _card.visible:
		_card_timer -= delta
		if _card_timer <= 0.0:
			_card.visible = false
			_advance()
		return
	var frame: Dictionary = _frames[_index]
	var hold := _frame_seconds(frame)
	_elapsed += delta * SPEEDS[_speed_idx]
	if _elapsed >= hold:
		_elapsed = 0.0
		_advance()


func _frame_seconds(frame: Dictionary) -> float:
	if frame.kind == "card":
		return 2.4
	var evt: Dictionary = frame.event
	var span := maxf(0.001, (float(evt.get("end_ms", 0)) - float(evt.get("start_ms", 0))) / 1000.0)
	return clampf(span, 1.2, 14.0)


func _advance() -> void:
	if _index >= _frames.size() - 1:
		_playing = false
		_update_controls()
		finished.emit()
		return
	_index += 1
	_apply_index(_index, true)
	if _frames[_index].kind == "card":
		_show_card(_frames[_index])


func _apply_index(index: int, rebuild: bool) -> void:
	_index = clampi(index, 0, maxi(_frames.size() - 1, 0))
	if rebuild:
		_stage.reset_branch(str(_branch.get("arm", "S")))
		for i in range(_index + 1):
			var frame: Dictionary = _frames[i]
			if frame.kind != "event":
				continue
			_stage.apply_event(frame.event, frame.arm, i == _index)
	_scrub.set_value_no_signal(_index)
	_time_label.text = "%d / %d" % [_index + 1, _frames.size()]
	var frame: Dictionary = _frames[_index]
	if frame.kind == "card":
		_speaker.text = "Вывод между этапами"
		_subtitle.text = frame.get("title", "")
	else:
		var evt: Dictionary = frame.event
		var who := str(evt.get("actor", ""))
		var name := str(ACTOR_NAME.get(who, who))
		var role := str(evt.get("role", ""))
		if not role.is_empty():
			name = role
		_speaker.text = name
		_subtitle.text = str(evt.get("line", ""))
	_transcript.select(_event_line(_index))
	_transcript.ensure_current_is_visible()
	_update_controls()


func _show_card(frame: Dictionary) -> void:
	_card_text.text = _card_body(frame)
	_card.visible = true
	_card_timer = 2.4
	_speaker.text = "Краткий вывод"
	_subtitle.text = frame.get("title", "")


func _card_body(frame: Dictionary) -> String:
	var wave := int(frame.get("wave", 0))
	var summary: Dictionary = _branch.get("summary", {})
	var waves: Array = summary.get("waves", [])
	if wave < waves.size() and waves[wave] is Dictionary:
		var row: Dictionary = waves[wave]
		var known := int(row.get("known", 0))
		var count := int(row.get("count", 0))
		if known < 2:
			return "Проверка T%d неполная: известно %d из 2 ответов." % [wave, known]
		return "На T%d: %d из 2 целевых кодов (уточнить противоречие · принять отказ)." % [wave, count]
	if wave == 0:
		return "Общая отправная точка для всех методов на этом seed."
	return "Переход к следующему этапу записи."


func _refresh_transcript() -> void:
	_transcript.clear()
	for item in _frames:
		var frame: Dictionary = item
		if frame.kind != "event":
			continue
		var evt: Dictionary = frame.event
		var who: String = str(ACTOR_NAME.get(str(evt.get("actor", "")), str(evt.get("actor", ""))))
		var line := str(evt.get("line", ""))
		if line.length() > 120:
			line = line.substr(0, 117) + "…"
		var id_txt := "?"
		if evt.get("id") != null:
			id_txt = str(int(evt.get("id")))
		_transcript.add_item("[%s] %s: %s" % [id_txt, who, line])


func _event_line(index: int) -> int:
	var n := 0
	for i in range(mini(index + 1, _frames.size())):
		if _frames[i].kind == "event":
			if i == index:
				return n
			n += 1
	return maxi(n - 1, 0)


func _on_transcript_pick(idx: int) -> void:
	var target := 0
	var seen := 0
	for i in range(_frames.size()):
		if _frames[i].kind != "event":
			continue
		if seen == idx:
			target = i
			break
		seen += 1
	_playing = false
	_apply_index(target, true)


func _on_scrub(value: float) -> void:
	_playing = false
	_apply_index(int(value), true)


func _toggle_play() -> void:
	if _frames.is_empty():
		return
	_playing = not _playing
	_elapsed = 0.0
	_update_controls()


func _step(delta: int) -> void:
	_playing = false
	_apply_index(_index + delta, true)


func _cycle_speed() -> void:
	_speed_idx = (_speed_idx + 1) % SPEEDS.size()
	_speed_btn.text = "×%s" % str(SPEEDS[_speed_idx])


func _update_controls() -> void:
	_scrub.max_value = maxi(_frames.size() - 1, 0)
	_play_btn.text = "Пауза" if _playing else "▶ Смотреть"
	_speed_btn.text = "×%s" % str(SPEEDS[_speed_idx])
	_status.text = "Состояние сцены восстановлено по журналу · без обязательных действий"


func _gui_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_SPACE:
				_toggle_play()
				accept_event()
			KEY_LEFT:
				_step(-1)
				accept_event()
			KEY_RIGHT:
				_step(1)
				accept_event()


func _label(size := 15, color := Color("#142e2c")) -> Label:
	var label := Label.new()
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", color)
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return label


func _btn(text: String, cb: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.pressed.connect(cb)
	return button


func _chip() -> PanelContainer:
	var chip := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = Color("#f0f4f2")
	style.border_color = Color("#a8bdb8")
	style.set_border_width_all(1)
	style.set_corner_radius_all(8)
	style.content_margin_left = 10
	style.content_margin_right = 10
	style.content_margin_top = 8
	style.content_margin_bottom = 8
	chip.add_theme_stylebox_override("panel", style)
	return chip