extends RefCounted

const TIMING = preload("res://playback/timing.gd")
const OBJ_IDS := {"cube": 0, "cylinder": 1, "куб": 0, "цилиндр": 1}
const OPS := ["noop", "move", "take", "put"]
const FIGURE_INDEX := {"mother": 0, "self": 1, "brother": 2}
const ACTOR_KEYS := ["mother", "self", "brother", "client", "psych"]

static func sha256_text(text: String) -> String:
	return text.sha256_text()

static func validate(data, frame_count: int) -> bool:
	if not data is Dictionary or data.get("version") != 2:
		return false
	if data.get("units") != "m" or not data.get("branches") is Dictionary:
		return false
	for b in ["A", "B"]:
		var frames = data.branches.get(b)
		if not frames is Array or frames.size() != frame_count:
			return false
		for frame in frames:
			if not _valid_frame(frame):
				return false
	return true

static func _figure_index(v) -> int:
	if v is String:
		return int(FIGURE_INDEX.get(v, -1))
	if typeof(v) == TYPE_INT and v >= 0 and v <= 2:
		return v
	return -1

static func _holder_index(v):
	if v == null:
		return null
	if v is String:
		return FIGURE_INDEX.get(v, null)
	if typeof(v) == TYPE_INT and v >= 0 and v <= 2:
		return v
	return null

static func normalize_branches(raw: Dictionary, frame_count: int) -> Dictionary:
	var out := {"A": [], "B": []}
	for label in ["A", "B"]:
		var frames = raw.get(label, [])
		for idx in range(frames.size()):
			var frame: Dictionary = frames[idx].duplicate(true)
			var tick := int(frame.get("tick", idx))
			if tick >= 1 and tick <= frame_count and tick == idx + 1:
				tick = idx
			frame["tick"] = tick
			frame["actor"] = _figure_index(frame.get("actor"))
			var objs: Array = []
			for o in frame.get("objects", []):
				var ob: Dictionary = o.duplicate()
				ob["held_by"] = _holder_index(o.get("held_by"))
				objs.append(ob)
			frame["objects"] = objs
			out[label].append(frame)
	return out

static func _valid_frame(frame) -> bool:
	if not frame is Dictionary:
		return false
	if typeof(frame.get("tick")) not in [TYPE_INT, TYPE_FLOAT]:
		return false
	var actor = frame.get("actor")
	if not (actor is String and ACTOR_KEYS.has(actor)) and not (
		typeof(actor) == TYPE_INT and actor >= 0 and actor <= 2
	):
		return false
	if not frame.get("objects") is Array:
		return false
	for o in frame.objects:
		if not o is Dictionary or not OBJ_IDS.has(o.get("id")):
			return false
		if not o.get("xyz") is Array or o.xyz.size() != 3:
			return false
		for v in o.xyz:
			if typeof(v) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(v):
				return false
		if typeof(o.get("yaw_deg")) not in [TYPE_INT, TYPE_FLOAT]:
			return false
		var hb = o.get("held_by")
		if hb != null:
			if hb is String:
				if not FIGURE_INDEX.has(hb):
					return false
			elif typeof(hb) != TYPE_INT or hb < 0 or hb > 2:
				return false
	var action = frame.get("action")
	if not action is Dictionary or not OPS.has(action.get("op")):
		return false
	if not frame.get("result") is Dictionary:
		return false
	if typeof(frame.result.get("accepted")) != TYPE_BOOL:
		return false
	if not frame.get("path") is Array:
		return false
	for pt in frame.path:
		if not pt is Array or pt.size() != 2:
			return false
	return true

static func frames_differ(a, b) -> bool:
	return JSON.stringify(a) != JSON.stringify(b)

static func sample_path(segs: Array, u: float) -> Vector2:
	if segs.is_empty():
		return Vector2.ZERO
	if segs.size() == 1:
		return segs[0]
	var total := 0.0
	var lens: Array = []
	for i in range(segs.size() - 1):
		var d: float = segs[i].distance_to(segs[i + 1])
		lens.append(d)
		total += d
	if total < 0.0001:
		return segs[0]
	var need = u * total
	for i in range(lens.size()):
		if need <= lens[i]:
			return segs[i].lerp(segs[i + 1], need / maxf(lens[i], 0.0001))
		need -= lens[i]
	return segs[-1]

## Положение актёра: позы из session + путь из spatial (без накопления между кадрами).
static func actor_xz(
	step: int,
	local_t: float,
	actor: int,
	path_actor: int,
	path: Array,
	prev_pose: Array,
	curr_pose: Array,
) -> Vector3:
	var u_pose = TIMING.pose_u(local_t)
	var start = Vector3(prev_pose[0], 0.0, prev_pose[1])
	var finish = Vector3(curr_pose[0], 0.0, curr_pose[1])
	if actor != path_actor or path.is_empty() or local_t < TIMING.WALK_START:
		return start.lerp(finish, smoothstep(0.0, 1.0, u_pose))
	var wu = TIMING.walk_u(local_t)
	var chain: Array[Vector2] = [Vector2(start.x, start.z)]
	for pt in path:
		chain.append(Vector2(pt[0], pt[1]))
	chain.append(Vector2(finish.x, finish.z))
	var xz = sample_path(chain, wu)
	return Vector3(xz.x, 0.0, xz.y)

static func grip_phase(action: Dictionary, local_t: float) -> Dictionary:
	var op = action.get("op", "noop")
	var bend := 0.0
	var grip := -1.0
	var gu = TIMING.grip_u(local_t)
	if op == "take" and local_t >= TIMING.TURN_END:
		bend = smoothstep(0.0, 1.0, gu)
		grip = smoothstep(0.0, 0.44, gu)
	elif op == "put" and local_t >= TIMING.TURN_END:
		bend = smoothstep(0.0, 1.0, 1.0 - gu)
		grip = smoothstep(0.0, 0.44, 1.0 - gu)
	return {"bend": bend, "grip": grip, "op": op}