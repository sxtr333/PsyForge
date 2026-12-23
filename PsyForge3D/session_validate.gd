extends RefCounted
class_name SessionValidate

const MOODS = [
	"тревога", "напряжение", "интерес", "спокойствие",
	"радость", "ожидание", "удивление",
]
const X_MIN = -3.0
const X_MAX = 3.0
const Z_MIN = -2.0
const Z_MAX = 1.5
const POSE_EPS = 0.0005
const ANGLE_EPS = 0.05

static func speakers_for(roles: Array) -> Array:
	var out = roles.duplicate()
	out.append("Клиент")
	out.append("Психолог")
	return out

static func validate(data) -> String:
	if not data is Dictionary:
		return "Файл сценария: ожидался объект JSON"
	if not data.has("roles") or not data.roles is Array:
		return "В сценарии нет списка roles"
	if data.roles.size() != 3:
		return "В roles нужно ровно три имени"
	var used = {}
	for name in data.roles:
		if not name is String or name.strip_edges() == "":
			return "Имя в roles должно быть непустой строкой"
		if used.has(name):
			return "Имена в roles не должны повторяться"
		used[name] = true
	if not data.has("branches") or not data.branches is Dictionary:
		return "В сценарии нет branches"
	for key in ["A", "B"]:
		if not data.branches.has(key):
			return "Нет ветки " + key
		var branch = data.branches[key]
		if not branch is Array:
			return "Ветка " + key + " должна быть массивом"
		if branch.is_empty():
			return "Ветка " + key + " пуста"
	var len_a = data.branches.A.size()
	var len_b = data.branches.B.size()
	if len_a != len_b:
		return "Ветки A и B разной длины (%d и %d)" % [len_a, len_b]
	var speakers = speakers_for(data.roles)
	for key in ["A", "B"]:
		var branch = data.branches[key]
		for tick in branch.size():
			var err = _validate_frame(branch[tick], tick, key, speakers)
			if err != "":
				return err
	return ""

static func _validate_frame(frame, tick: int, branch: String, speakers: Array) -> String:
	var step = tick + 1
	var head = "Ветка %s, шаг %d: " % [branch, step]
	if not frame is Dictionary:
		return head + "кадр должен быть объектом"
	if not frame.has("speaker") or not frame.speaker is String:
		return head + "нет speaker"
	if not speakers.has(frame.speaker):
		return head + "неизвестный говорящий"
	if not frame.has("line") or not frame.line is String or frame.line.strip_edges() == "":
		return head + "пустая реплика"
	if not frame.has("poses") or not frame.poses is Array or frame.poses.size() != 3:
		return head + "нужно ровно три позы"
	for i in frame.poses.size():
		var p = frame.poses[i]
		if not p is Array or p.size() != 4:
			return head + "поза %d неверного формата" % (i + 1)
		if not (p[0] is int or p[0] is float):
			return head + "x позы %d должен быть числом" % (i + 1)
		if not (p[1] is int or p[1] is float):
			return head + "z позы %d должен быть числом" % (i + 1)
		if not (p[2] is int or p[2] is float):
			return head + "угол позы %d должен быть числом" % (i + 1)
		var x = float(p[0])
		var z = float(p[1])
		if x < X_MIN or x > X_MAX or z < Z_MIN or z > Z_MAX:
			return head + "координаты вне допустимых границ"
		if not p[3] is String or not MOODS.has(p[3]):
			return head + "неизвестная эмоция «%s»" % str(p[3])
	return ""

static func frames_equal(a, b) -> bool:
	if a.speaker != b.speaker or a.line != b.line:
		return false
	for i in 3:
		var pa = a.poses[i]
		var pb = b.poses[i]
		if not is_equal_approx(float(pa[0]), float(pb[0])):
			return false
		if not is_equal_approx(float(pa[1]), float(pb[1])):
			return false
		if not is_equal_approx(float(pa[2]), float(pb[2])):
			return false
		if pa[3] != pb[3]:
			return false
	return true

static func first_difference(frames: Dictionary) -> int:
	var a = frames["A"]
	var b = frames["B"]
	for tick in a.size():
		if not frames_equal(a[tick], b[tick]):
			return tick
	return -1

static func branches_match(frames: Dictionary) -> bool:
	return first_difference(frames) < 0