extends SceneTree

const SessionValidate = preload("res://session_validate.gd")
const BEAT = 5.0
const SEEK_SAMPLE = 1.4

func _initialize():
	call_deferred("verify")

func session_path() -> String:
	var file = "res://session.json"
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--session="):
			file = arg.trim_prefix("--session=")
	return file

func _fail(msg: String, code: int = 4) -> void:
	push_error(msg)
	quit(code)

func verify() -> void:
	var path = session_path()
	if not FileAccess.file_exists(path):
		_fail("Нет файла сценария: " + path, 2)
		return
	var raw = FileAccess.get_file_as_string(path)
	var data = JSON.parse_string(raw)
	if data == null:
		_fail("Файл сценария: неверный JSON", 2)
		return
	var schema_err = SessionValidate.validate(data)
	if schema_err != "":
		_fail(schema_err, 3)
		return

	var room = load("res://room.tscn").instantiate()
	root.add_child(room)
	room.set_process(false)
	await process_frame

	var ticks = room.frames["A"].size()
	var first_diff = room.first_diff_tick

	room.running = true
	await process_frame
	if not room.running:
		_fail("Пауза: ожидался запущенный проигрыватель", 5)
		return
	room.toggle()
	if room.running:
		_fail("Пауза не сработала", 5)
		return
	room.toggle()
	if not room.running:
		_fail("Повторный пуск не сработал", 5)
		return
	room.toggle()

	for branch_key in ["A", "B"]:
		room.switch(branch_key)
		for tick in ticks:
			room.seek(tick * BEAT + SEEK_SAMPLE)
			room.update_scene()
			if room.current_step() != tick:
				_fail("Ветка %s: на времени шага %d получен шаг %d" % [
					branch_key, tick + 1, room.current_step() + 1], 5)
				return
			var frame = room.frames[branch_key][tick]
			if room.subtitle.text != frame.line or room.speaker.text != frame.speaker:
				_fail("Ветка %s, шаг %d: подпись не совпала" % [branch_key, tick + 1], 5)
				return
			for i in range(3):
				var p = frame.poses[i]
				var root3 = room.people[i].root
				var pos = Vector3(float(p[0]), 0.0, float(p[1]))
				if not root3.position.is_equal_approx(pos):
					_fail("Ветка %s, шаг %d: позиция фигуры %d" % [branch_key, tick + 1, i + 1], 5)
					return
				if not is_equal_approx(root3.rotation.y, deg_to_rad(float(p[2]))):
					_fail("Ветка %s, шаг %d: угол фигуры %d" % [branch_key, tick + 1, i + 1], 5)
					return
				if not room.tags[i].text.contains(str(p[3])):
					_fail("Ветка %s, шаг %d: эмоция фигуры %d" % [branch_key, tick + 1, i + 1], 5)
					return

	room.seek(room.end_time())
	room.update_scene()
	if room.current_step() != ticks - 1:
		_fail("Конец записи: неверный последний шаг", 5)
		return
	if room.seconds < room.end_time() - 0.01:
		_fail("Конец записи: время не дошло до финала", 5)
		return

	var diff_human = "нет" if first_diff < 0 else str(first_diff + 1)
	print("REPLAY OK %d/%d расхождение_шаг=%s" % [ticks, ticks, diff_human])
	quit(0)