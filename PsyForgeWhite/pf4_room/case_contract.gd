extends RefCounted
## PF4 case session contract (Godot side). Matches PF4 scene JSON + optional RUN/index.json hooks.

const SCHEMA_INDEX := "pf4-index-v1"
const ARMS := ["C", "A", "B"]
const MOODS := [
	"ожидание",
	"тревога",
	"напряжение",
	"интерес",
	"удивление",
	"радость",
	"спокойствие",
]
const MAX_FRAMES := 5000
const MAX_LINE := 3000


static func frame_span(step: int) -> Vector2i:
	## BRIEF §2.1: frame_from = 2(step−1), frame_to = frame_from+1 (1-based step).
	var s := maxi(step, 1)
	var from := 2 * (s - 1)
	return Vector2i(from, from + 1)


static func load_json(path: String) -> Variant:
	if not FileAccess.file_exists(path):
		return null
	return JSON.parse_string(FileAccess.get_file_as_string(path))


static func validate_session(data: Variant) -> Dictionary:
	var err := {"ok": false, "reason": "", "arms": [] as Array[String], "steps": 0, "roles": []}
	if not data is Dictionary:
		err.reason = "корень не объект"
		return err
	if not data.get("roles") is Array or data.roles.size() != 3:
		err.reason = "нужны ровно три роли"
		return err
	var speakers: Array[String] = []
	for s in data.roles:
		if not s is String or s.strip_edges() == "" or s.length() > 24 or "\n" in s:
			err.reason = "некорректная роль"
			return err
		speakers.append(s)
	if not data.get("branches") is Dictionary:
		err.reason = "нет branches"
		return err
	var branches: Dictionary = data.branches
	if not branches.get("A") is Array or not branches.get("B") is Array:
		err.reason = "нужны ветки A и B"
		return err
	var n_a: int = branches.A.size()
	var n_b: int = branches.B.size()
	if n_a < 1 or n_a > MAX_FRAMES or n_a != n_b:
		err.reason = "длина A/B"
		return err
	var arms: Array[String] = ["A", "B"]
	if branches.get("C") is Array:
		if branches.C.size() != n_a:
			err.reason = "длина C"
			return err
		arms = ["C", "A", "B"]
	for arm in arms:
		var frames: Array = branches[arm]
		for line in frames:
			if not _validate_line(line, speakers):
				err.reason = "кадр ветки %s" % arm
				return err
	err.ok = true
	err.arms = arms
	err.steps = n_a
	err.roles = speakers
	return err


static func _validate_line(line: Variant, speakers: Array[String]) -> bool:
	if not line is Dictionary:
		return false
	if not line.get("speaker") in speakers or not line.get("line") is String:
		return false
	if line.line.length() > MAX_LINE:
		return false
	if not line.get("poses") is Array or line.poses.size() != 3:
		return false
	for p in line.poses:
		if not p is Array or p.size() != 4 or not p[3] in MOODS:
			return false
		for j in range(3):
			if typeof(p[j]) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(p[j]):
				return false
		if absf(p[0]) > 4.8 or absf(p[1]) > 3.5 or absf(p[2]) > 360:
			return false
	if line.has("action") and line.action != null and not line.action is String:
		return false
	return true


static func ensure_control_branch(data: Dictionary) -> Dictionary:
	## If C is absent, expose synthetic control identical to A (poses/actions), marked in meta only.
	var out := data.duplicate(true)
	if not out.branches.get("C") is Array:
		out.branches["C"] = out.branches.A.duplicate(true)
		out["_control_synthetic"] = true
	else:
		out["_control_synthetic"] = false
	return out


static func parse_index_header(data: Variant) -> Dictionary:
	var err := {"ok": false, "reason": ""}
	if not data is Dictionary:
		err.reason = "index не объект"
		return err
	if data.get("schema", "") != SCHEMA_INDEX:
		err.reason = "schema не %s" % SCHEMA_INDEX
		return err
	if not data.get("experiments") is Array:
		err.reason = "нет experiments"
		return err
	err.ok = true
	err.run_id = str(data.get("run_id", ""))
	err.experiments = data.experiments
	err.warnings = data.get("warnings", [])
	return err


static func resolve_scene_ref(run_root: String, scene_ref: String) -> String:
	if scene_ref == "":
		return ""
	if scene_ref.begins_with("/") or scene_ref.contains(".."):
		return ""
	return run_root.path_join(scene_ref)