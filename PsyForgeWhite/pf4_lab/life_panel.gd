extends RefCounted
## Native controls for the deterministic story. The lab owns navigation/playback.

const PLACE := {
	"session": "Сессия",
	"home": "Дом",
	"work": "Работа",
	"consequence": "Итог дома",
	"check": "Проверка",
}
const COLORS := {
	"session": "e3ecff",
	"home": "e0f0e9",
	"work": "fff1da",
	"consequence": "f7e9f6",
	"check": "ebedf2",
}
const FACTS := {
	"home": "Решение дома", "promise": "Обещание", "work": "Сообщение",
	"item": "Предмет", "open_question": "Открытый вопрос",
	"work_refusal": "Отказ коллеги", "check_refusal": "Отказ (проверка)", "note": "Собственная заметка",
}
const WHO := {"roman": "Роман", "mother": "мама", "colleague": "коллега", "guide": "ведущий"}


static func _pos(value: Variant) -> String:
	if value == null:
		return "—"
	if value is Dictionary:
		if value.has("position"):
			return str(value.position)
		if value.has("accepted"):
			return "принят" if value.accepted else "принятие не подтверждено"
		if value.has("due"):
			var variants := {"pending": "ожидается", "fulfilled": "выполнено", "missed": "пропущено"}
			return "%s · %s" % [value.due, variants.get(value.get("status", ""), "—")]
		for key in ["text", "message", "quote"]:
			if value.get(key) is String:
				return str(value[key])
		if value.has("status"):
			return "сообщение не отправлено" if value.status == "missed" else str(value.status)
	return str(value)


static func _render_state(lab, parent: Node, ep: Dictionary) -> void:
	for change in ep.get("state_changes", []):
		var key := str(change.field).get_slice(".", 1)
		lab._label(parent, "%s: %s → %s" % [
			FACTS.get(key, key), _pos(change.before), _pos(change.after),
		], 13, lab.MUTED, true)


static func _episode_facts(lab, parent: Node, ep: Dictionary, show_empty := false, show_item := true) -> void:
	var item: Variant = ep.get("item")
	if show_item and item is Dictionary:
		lab._label(parent, "Предмет: %s · %s" % [item.name, _pos(item)], 13, lab.MUTED, true)
	_render_state(lab, parent, ep)
	if show_empty and item == null and ep.get("state_changes", []).is_empty():
		lab._label(parent, "В журнале нет изменений.", 13, lab.MUTED, true)


static func _compare_facts(lab, panel: Node, left: Dictionary, right: Dictionary, show_item := true) -> void:
	if left.get("item") == right.get("item") and left.get("state_changes") == right.get("state_changes"):
		lab._label(panel, "Итог шага одинаков в обеих ветках", 14, lab.BLUE, true)
		_episode_facts(lab, panel, left, true)
		return
	for side in [["Слева", lab.arm, left, "edf4ff"], ["Справа", lab.other_arm, right, "fff4ef"]]:
		var column: VBoxContainer = lab._column(_comparison_card(lab, panel, side[3]), 2)
		lab._label(column, "%s · %s" % [side[0], lab._condition(side[1])], 13, lab.BLUE, true)
		_episode_facts(lab, column, side[2], true, show_item)


static func _compare_items(lab, panel: Node, left: Dictionary, right: Dictionary) -> void:
	for side in [["Слева", lab.arm, left.get("item"), "edf4ff"], ["Справа", lab.other_arm, right.get("item"), "fff4ef"]]:
		var item: Variant = side[2]
		var title := str(item.name) if item is Dictionary else "Предмет"
		var caption := "%s: %s" % [title.left(1).to_upper() + title.substr(1), _pos(item)]
		var column: VBoxContainer = lab._column(_comparison_card(lab, panel, side[3]), 2)
		lab._label(column, "%s · %s" % [side[0], lab._condition(side[1])], 13, lab.BLUE, true)
		lab._label(column, caption, 13, lab.MUTED, true)


static func _comparison_card(lab, panel: Node, fill: String) -> PanelContainer:
	var card: PanelContainer = lab._card(panel, fill)
	if lab._compact_layout():
		card.add_theme_stylebox_override("panel", lab._style(fill, "d3ddec", 9, 8, 4))
	return card


static func _fork_actions(lab, panel: Node, before_answer: bool) -> void:
	var actions: HBoxContainer = lab._row(panel, 5)
	# Keep both labels and the room width when opening the explanation.
	actions.theme = lab.compact_toolbar_theme
	var why: Button = lab._button(actions, "Почему отличается?", lab._story_explain)
	why.name = "StoryWhy"
	why.disabled = before_answer
	if before_answer:
		why.tooltip_text = "Сравнение последствий доступно в фазе «Ответ»."
	var original: Button = lab._button(actions, "К исходной истории", lab._story_return)
	for button in [why, original]:
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		button.add_theme_font_size_override("font_size", 13)


static func event(lab, ep: Dictionary, saved: OptionButton) -> void:
	var panel: VBoxContainer = lab.panel_body
	var before_answer: bool = lab._is_event_phase()
	var other: Dictionary = lab._episode(lab.other_arm, lab.step)
	var left_line := str(ep.prompt_visible) if before_answer or not ep.follow_up is String else str(ep.follow_up)
	var right_line := str(other.get("prompt_visible", "")) if before_answer or not other.get("follow_up") is String else str(other.follow_up)
	var compare: bool = lab.together and not other.is_empty()
	var different_quotes: bool = compare and left_line != right_line and (before_answer or ep.scene_type != "session")
	var facts_first: bool = lab._compact_layout() and compare and not before_answer and not different_quotes \
		and (ep.get("item") != other.get("item") or ep.get("state_changes") != other.get("state_changes"))
	var item_first: bool = compare and not before_answer and not different_quotes \
		and ep.get("item") != other.get("item")
	var action_first: bool = item_first and lab.exp.has("fork")
	if facts_first and not item_first:
		_compare_facts(lab, panel, ep, other)
	lab._label(panel, "%s  /  %s" % [ep.event_id, ep.location], 21, lab.INK, true)
	if action_first:
		_fork_actions(lab, panel, before_answer)
	if item_first:
		_compare_items(lab, panel, ep, other)
	if action_first and saved != null:
		# Answer and explanation are the current task; keep switching variants below them.
		panel.move_child(saved, -1)
	lab._label(panel, "%s · %s" % [ep.title, ep.partner], 14, lab.BLUE, true)
	if lab.exp.has("fork") and not action_first:
		_fork_actions(lab, panel, before_answer)
	if different_quotes:
		for side in [["Слева", lab.arm, left_line, "edf4ff", "Left"], ["Справа", lab.other_arm, right_line, "fff4ef", "Right"]]:
			var compact: bool = lab._compact_layout()
			var quote: Label = lab._label(_comparison_card(lab, panel, side[3]), "%s · %s\n%s" % [side[0], lab._condition(side[1]), side[2]],
				13 if compact else 14, lab.INK, true)
			quote.name = "StoryConsequence" + str(side[4])
	elif not before_answer and ep.get("follow_up") is String:
		lab._label(lab._card(panel, "edf4ff"), ep.follow_up, 15, lab.INK, true)
	var options: Array = ep.get("available_actions", [])
	if not options.is_empty() and not lab.exp.has("fork"):
		lab._label(panel, "Выбрать другой поступок", 15, lab.INK, true)
		for choice in options:
			if choice.action != ep.action:
				var button: Button = lab._button(panel, str(choice.label).capitalize(),
					lab._story_fork.bind(str(ep.canonical_arm), int(ep.step), str(choice.action)))
				button.tooltip_text = str(choice.line)
				button.name = "StoryAction_" + str(choice.action)
	if compare:
		if not before_answer and (not facts_first or item_first):
			_compare_facts(lab, panel, ep, other, not item_first)
		var title := "Известно слева до ответа · " if before_answer else "Журнал слева · "
		lab._label(panel, title + lab._condition(lab.arm), 13, lab.BLUE, true)
	elif before_answer:
		lab._label(panel, "Известно до ответа", 13, lab.BLUE, true)
	else:
		_episode_facts(lab, panel, ep)
	var obs: Array = []
	for person in ep.get("observed_by", []):
		obs.append(WHO.get(person, person))
	lab._label(panel, "Видели: " + ", ".join(obs), 13, lab.MUTED, true)
	for info in ep.get("available_information", []):
		var seen := PackedStringArray()
		for person in info.get("seen_by", []):
			seen.append(WHO.get(person, person))
		lab._label(panel, "%s · %s\n%s" % [info.event_id, ", ".join(seen), info.text], 13, lab.MUTED, true)
	for cause in ep.get("causes", []):
		_link(lab, cause.event_id, cause.text)
	lab._label(panel, lab.exp.disclaimer, 13, lab.MUTED, true)


static func timeline(lab) -> void:
	var panel: VBoxContainer = lab.panel_body
	if not lab.story_search_open:
		lab._label(panel, "Временная шкала", 21, lab.INK, true)
		lab._label(panel, "Общее расписание; последствия и память независимы.", 13, lab.MUTED, true)
	var tools: HBoxContainer = lab._row(panel, 5)
	var filter: OptionButton = lab._option(tools, "Показать события собеседника. Открытие списка ставит воспроизведение на паузу.")
	filter.name = "StoryPartnerFilter"
	filter.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var toggle: Button = lab._button(tools, "Закрыть поиск" if lab.story_search_open else "Поиск", func():
		lab.story_search_open = not lab.story_search_open
		if lab.story_search_open:
			lab._pause_here()
			lab._update_play()
		else:
			lab.story_search_query = ""
		lab._refresh_panel(false)
		if lab.story_search_open:
			var field := panel.find_child("StorySearchField", true, false) as LineEdit
			field.call_deferred("grab_focus"), true)
	toggle.name = "StorySearchToggle"
	toggle.set_pressed_no_signal(lab.story_search_open)
	var participants := ["", "mother", "colleague", "guide"]
	var labels := ["Все собеседники", "Мама", "Коллега", "Ведущий"]
	for label in labels:
		filter.add_item(label)
	filter.select(maxi(0, participants.find(lab.story_partner_filter)))
	filter.item_selected.connect(func(i: int):
		lab.story_partner_filter = participants[i]
		lab._refresh_panel(false))
	# Don't rebuild/dismiss the open popup as playback advances a step.
	filter.get_popup().about_to_popup.connect(func():
		lab._pause_here()
		lab._update_play())
	var search: LineEdit
	if lab.story_search_open:
		search = LineEdit.new()
		search.name = "StorySearchField"
		search.placeholder_text = "Номер или слова из события"
		search.tooltip_text = "Поиск по номеру, теме, месту и внешнему событию. Реплики и последствия не ищутся."
		search.max_length = 100
		search.clear_button_enabled = true
		search.add_theme_color_override("font_color", lab.INK)
		search.add_theme_color_override("font_placeholder_color", lab.MUTED)
		search.add_theme_color_override("caret_color", lab.INK)
		search.add_theme_stylebox_override("normal", lab._style("ffffff", "cad5e4", 8, 8, 6))
		search.add_theme_stylebox_override("focus", lab._style("ffffff", "6591d2", 8, 8, 6))
		search.text = lab.story_search_query
		panel.add_child(search)
	var results: VBoxContainer = lab._column(panel, 8)
	_timeline_results(lab, results)
	if search != null:
		search.text_changed.connect(func(value: String):
			lab.story_search_query = value
			for child in results.get_children():
				results.remove_child(child)
				child.queue_free()
			_timeline_results(lab, results))


static func _timeline_matches(slot: Dictionary, query: String) -> bool:
	if query.is_empty():
		return true
	var number := query.trim_prefix("e").trim_prefix("е")
	if number.is_valid_int():
		return int(number) == int(slot.step)
	var text := "%s %s %s %s %s" % [slot.id, slot.title, slot.location, slot.observation, WHO.get(slot.partner_id, "")]
	text = text.to_lower().replace("ё", "е")
	for word in query.split(" ", false):
		if not text.contains(word):
			return false
	return true


static func _timeline_hidden_notice(lab, panel: VBoxContainer, query: String) -> void:
	var row: HBoxContainer = lab._row(panel, 5)
	var criterion := "фильтром" if query.is_empty() else ("поиском" if lab.story_partner_filter.is_empty() else "фильтром и поиском")
	lab._label(row, "E%03d скрыт %s" % [lab.step + 1, criterion], 13, lab.MUTED, true)
	var reset: Button = lab._button(row, "Показать все", func():
		lab.story_partner_filter = ""
		lab.story_search_query = ""
		lab._refresh_panel(false))
	reset.name = "StoryResetFilter"


static func _timeline_results(lab, panel: VBoxContainer) -> void:
	var slots: Array = lab.exp.timeline
	var query := str(lab.story_search_query).strip_edges().to_lower().replace("ё", "е").replace("\t", " ")
	var matching: Array = []
	var current_shown := false
	for slot in slots:
		if not lab.story_partner_filter.is_empty() and slot.partner_id != lab.story_partner_filter:
			continue
		if not _timeline_matches(slot, query):
			continue
		matching.append(slot)
		current_shown = current_shown or int(slot.step) - 1 == lab.step
	lab._label(panel, "Показано событий: %d из %d" % [matching.size(), slots.size()], 13, lab.MUTED, true)
	var show_hidden: bool = not current_shown and (not lab.story_partner_filter.is_empty() or not query.is_empty())
	var search_has_results := not query.is_empty() and not matching.is_empty()
	if show_hidden and not search_has_results:
		_timeline_hidden_notice(lab, panel, query)
	if matching.is_empty():
		lab._label(panel, "Нет событий по этим условиям.", 13, lab.MUTED, true)
	var grid := GridContainer.new()
	var single_result := search_has_results and matching.size() == 1
	grid.columns = 1 if single_result else 4
	grid.add_theme_constant_override("h_separation", 3)
	grid.add_theme_constant_override("v_separation", 4)
	panel.add_child(grid)
	for slot in matching:
		var index := int(slot.step) - 1
		var marker := str(PLACE.get(slot.scene_type, slot.scene_type))
		var b: Button = lab._button(grid, "%02d\n%s" % [index + 1, marker], lab._seek.bind(index), true)
		if single_result:
			b.text = "%s · %s · %s" % [slot.id, marker, slot.title]
			b.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
			b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.name = "StoryEvent_" + str(slot.id)
		b.tooltip_text = "%s · %s\n%s" % [slot.id, slot.title, slot.observation]
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.add_theme_font_size_override("font_size", 12)
		b.add_theme_stylebox_override("normal", lab._style(COLORS[slot.scene_type], "", 5, 3, 5))
		b.add_theme_stylebox_override("pressed", lab._style(COLORS[slot.scene_type], "2352af", 5, 3, 5))
		b.set_pressed_no_signal(index == lab.step)
	if show_hidden and search_has_results:
		_timeline_hidden_notice(lab, panel, query)
	lab._label(panel, "Итоги всей истории", 16, lab.INK)
	for branch in [lab.arm, lab.other_arm]:
		var totals: Dictionary = lab.exp.summary.get(branch, {})
		if totals.is_empty():
			continue
		var count: int = int(totals.settled_promises)
		var promised := "%d/%d" % [int(totals.fulfilled_promises), count] if count > 0 else "—"
		var refused := "%d/%d" % [int(totals.accepted_refusals), int(totals.explicit_refusals)] if int(totals.explicit_refusals) > 0 else "—"
		var missed := str(int(totals.missed_promises)) if count > 0 else "—"
		lab._label(lab._card(panel), "%s\nСрок соблюдён: %s · Сроки пропущены: %s\nОтказ принят: %s · Эпизоды пропущены: %s\nОткрытые вопросы: %d" % [
			lab._condition(branch), promised, missed, refused, int(totals.missing_episodes),
			totals.open_questions.size(),
		], 13, lab.INK, true)
	var different := PackedStringArray()
	var differing_steps := PackedInt32Array()
	for i in range(lab.n_steps):
		var a: Dictionary = lab._episode(lab.arm, i)
		var b: Dictionary = lab._episode(lab.other_arm, i)
		if a.action != b.action or a.response_text != b.response_text \
				or a.prompt_visible != b.prompt_visible or a.follow_up != b.follow_up \
				or a.item != b.item or a.state_changes != b.state_changes:
			different.append(str(a.event_id))
			differing_steps.append(i)
	lab._label(panel, "Различаются реплики, действия или последствия: " + (
		", ".join(different) if not different.is_empty() else "нет"), 13, lab.MUTED, true).name = "StoryDivergenceSummary"
	if not differing_steps.is_empty():
		var jumps := GridContainer.new()
		jumps.columns = 4
		panel.add_child(jumps)
		for i in range(differing_steps.size()):
			var at := differing_steps[i]
			var id := different[i]
			var jump: Button = lab._button(jumps, id, func():
				lab._seek(at)
				lab._set_tab(0))
			jump.name = "StorySummaryJump_" + id
			jump.tooltip_text = "Открыть сравнение в " + id
			jump.size_flags_horizontal = Control.SIZE_EXPAND_FILL


static func memory(lab, ep: Dictionary) -> void:
	var panel: VBoxContainer = lab.panel_body
	lab._label(panel, "Память Романа", 21, lab.INK)
	lab._label(panel, "%s · только эта ветка" % lab._condition(lab.arm), 13, lab.BLUE, true)
	for link in ep.get("memory_links", []):
		lab._label(panel, "«%s»" % link.quote, 15, lab.INK, true)
		_link(lab, link.event_id, "Исходная фраза")
		_link(lab, link.note_event_id, "Когда появилась заметка")
	var before_answer: bool = lab._is_event_phase()
	var own_note: Variant = null if before_answer else ep.get("note")
	if own_note is Dictionary:
		lab._label(panel, own_note.text, 14, lab.INK, true)
		_link(lab, own_note.source_event_id, "Фраза, которую записал Роман")
	if ep.get("memory_links", []).is_empty() and own_note == null:
		var line := "На этой фазе нет показанных воспоминаний." if before_answer else "На этом шаге Роман не использует и не записывает заметку."
		lab._label(panel, line, 14, lab.MUTED, true)


static func relation_context(lab, branch: String, ep: Dictionary) -> void:
	var prefix := str(ep.topic) + "."
	var values: Dictionary = {}
	var before_answer: bool = lab._is_event_phase()
	for index in range(lab.step + (0 if before_answer else 1)):
		var row: Dictionary = lab._episode(branch, index)
		for change in row.get("state_changes", []):
			var field := str(change.field)
			if field.begins_with(prefix):
				values[field.trim_prefix(prefix)] = change.after
	var lines := PackedStringArray(["%s · %s %s" % [
		lab._condition(branch), "до ответа в" if before_answer else "после ответа в", ep.event_id,
	]])
	for field in ["promise", "open_question", "work_refusal", "item"]:
		if values.has(field):
			lines.append("%s: %s" % [FACTS[field], _pos(values[field])])
	if lines.size() == 1:
		lines.append("По этой теме ещё нет изменений договорённости.")
	lab._label(lab._card(lab.panel_body, "edf4ff"), "\n".join(lines), 14, lab.INK, true)


static func explain(lab, result: Dictionary) -> void:
	var panel: VBoxContainer = lab.panel_body
	lab._label(panel, "Почему отличается?", 21, lab.INK)
	lab._button(panel, "Назад к событию", lab._story_hide_explain).name = "StoryWhyBack"
	lab._label(panel, "Записи наблюдений и действий; не догадки о мотивах.", 13, lab.MUTED, true)
	if result.get("changed") != true:
		lab._label(panel, "На выбранном шаге журнал совпадает.", 14, lab.MUTED, true)
	for side in ["base", "fork"]:
		lab._label(panel, "Как было" if side == "base" else "Мой вариант", 15, lab.BLUE)
		for row in result.get(side, {}).get("events", []):
			var card: PanelContainer = lab._card(panel, "f2f6fe" if side == "base" else "fff4ef")
			var column: VBoxContainer = lab._column(card, 4)
			lab._label(column, "%s · %s" % [row.event_id, row.observation], 13, lab.INK, true)
			lab._label(column, str(row.decision.line), 13, lab.INK, true)
			if row.get("follow_up") is String:
				lab._label(column, row.follow_up, 13, lab.MUTED, true)
			_render_state(lab, column, row)
			lab._button(column, "К событию %s ↗" % row.event_id,
				lab._seek.bind(int(str(row.event_id).trim_prefix("E")) - 1))


static func _link(lab, id: String, text: String) -> void:
	var number := int(id.trim_prefix("E")) - 1
	var b: Button = lab._button(lab.panel_body, "%s ↗" % id, lab._seek.bind(number))
	b.name = "StorySource_" + id
	b.tooltip_text = text
	lab._label(lab.panel_body, text, 13, lab.MUTED, true)
