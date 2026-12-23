extends RefCounted
## Ordered research phases with concrete event ids from committed history.

const STEPS := [
	{"id": "meeting", "title": "Встреча", "note": "Кабинет W1"},
	{"id": "memory", "title": "Память", "note": "Согласие и точная цитата W3"},
	{"id": "outside", "title": "Вне кабинета", "note": "Жизненное испытание W2"},
	{"id": "consequence", "title": "Последствие", "note": "Правило мира после решения"},
	{"id": "retest", "title": "Повторная проверка", "note": "Отделение W4"},
]

const _CONSEQUENCE := ["receipt", "undelivered", "request_received", "request_undelivered", "talk_held"]


static func phase_for(event: Dictionary) -> String:
	var kind := str(event.get("type", event.get("kind", "")))
	var world := str(event.get("world_id", ""))
	if kind in ["recall", "memory_consent"] or world == "W3":
		return "memory"
	if kind in _CONSEQUENCE:
		return "consequence"
	if world == "W4":
		return "retest"
	if world == "W2":
		return "outside"
	if world == "W1":
		return "meeting"
	return ""


static func build(events: Array) -> Array:
	var buckets := {}
	for step in STEPS:
		buckets[step.id] = []
	for event in events:
		if not event is Dictionary or not event.has("id"):
			continue
		var slot := phase_for(event)
		if slot.is_empty():
			continue
		buckets[slot].append(event)
	var rows: Array = []
	for step in STEPS:
		rows.append({"id": step.id, "title": step.title, "note": step.note, "events": buckets[step.id]})
	return rows