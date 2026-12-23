extends Control
## PF6 playback stage: read-only white room, reuses pf5/stage/room.gd visuals.

const PF5_STAGE := preload("res://pf5/stage/stage.gd")
const PLACES := {
	"слева": Vector2(-1.6, -0.6),
	"справа": Vector2(1.6, -0.6),
	"дальше": Vector2(0.0, -2.1),
	"ближе": Vector2(0.0, -0.8),
}
const PHYSICAL := ["f1", "f2", "f3"]

var core: Control
var _arm := "S"
var _location := "Кабинет"
var _figures: Dictionary = {}
var _feels: Dictionary = {}
var _approach: Dictionary = {}
var _role_to_id: Dictionary = {}
var _speaker := ""
var _note := ""
var _glide := false
var _request := ""

func _ready() -> void:
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	core = PF5_STAGE.new()
	core.read_only = true
	add_child(core)
	core.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)


func set_request(text: String) -> void:
	_request = text.strip_edges()


func reset_branch(arm: String) -> void:
	_arm = arm
	_figures.clear()
	_feels.clear()
	_approach.clear()
	_role_to_id.clear()
	_speaker = ""
	_note = ""
	_location = "Кабинет"
	_push()


func apply_event(event: Dictionary, arm: String, glide: bool = false) -> void:
	_glide = glide
	_arm = arm
	var who := str(event.get("actor", ""))
	var wave := int(event.get("wave", 0))
	if who == "world" and str(event.get("action", "")) in ["situation", "open"]:
		if wave == 0 or str(event.get("action", "")) == "situation":
			_location = "Вне встречи · проверка"
		elif str(event.get("action", "")) == "open":
			_location = "Кабинет · встреча %d" % wave
	_speaker = who
	if event.has("figures") and event.figures is Dictionary:
		_figures = event.figures.duplicate(true)
		_rebuild_role_map()
	var role_now := str(event.get("role", ""))
	var feel_now := str(event.get("feel", "")).strip_edges()
	if not role_now.is_empty() and not feel_now.is_empty():
		_feels[role_now] = feel_now
	if event.has("approach") and event.approach is Dictionary:
		_approach = event.approach.duplicate(true)
	var change := str(event.get("change", ""))
	if change == "released":
		var role := str(event.get("role", ""))
		if role in _role_to_id:
			_role_to_id.erase(role)
	if str(event.get("action", "")) == "close":
		_figures.clear()
		_feels.clear()
		_approach.clear()
		_role_to_id.clear()
		_note = "Роли сняты"
	else:
		_note = _movement_note(event)
	_push()


func set_camera(yaw: float, pitch: float, zoom: float) -> void:
	core.set_camera(yaw, pitch, zoom)


func _rebuild_role_map() -> void:
	var roles: Array = []
	for role in _figures:
		roles.append(str(role))
	roles.sort()
	_role_to_id.clear()
	for i in range(mini(roles.size(), PHYSICAL.size())):
		_role_to_id[roles[i]] = PHYSICAL[i]


func _movement_note(event: Dictionary) -> String:
	var change := str(event.get("change", ""))
	var role := str(event.get("role", ""))
	match change:
		"nominate":
			return "Предложено место для «%s»" % role if not role.is_empty() else ""
		"moved":
			return "«%s» перемещён" % role if not role.is_empty() else "Запрошено другое место"
		"occupied":
			return "Место занято — перемещение не выполнено"
		"released":
			return "«%s» снят с роли" % role if not role.is_empty() else "Отказ от роли"
		_:
			return ""


func _push() -> void:
	var snap := {
		"read_only": true,
		"placement_enabled": false,
		"animate_objects": false,
		"client_present": false,
		"client_label": "Энди",
		"guide_label": "Ведущая",
		"location": _request if not _request.is_empty() else _location,
		"feedback": _note,
		"active_speaker": _active_speaker(),
		"figures": _figure_snap(),
		"objects": {},
		"glide": _glide,
		"look": _field_look(),
		"view_size": 4.2,
	}
	if _arm in ["D", "K"]:
		snap.guide_present = true
		snap.chair_visible = true
		snap.figures = {}
	elif _location.begins_with("Вне"):
		snap.guide_present = false
		snap.chair_visible = false
		snap.figures = {}
	else:
		snap.guide_present = false
		snap.chair_visible = false
	core.render(snap)


func _active_speaker() -> String:
	match _speaker:
		"client": return "client"
		"guide": return "guide"
		"representative":
			var role := str(_last_role())
			if role in _role_to_id:
				return _role_to_id[role]
			return ""
		_: return ""


func _last_role() -> String:
	return str(_figures.keys()[0]) if not _figures.is_empty() else ""


func _field_look() -> Dictionary:
	var sum := Vector2.ZERO
	var count := 0
	for role in _figures:
		var at := _pose_of(str(role))
		if is_nan(at.x):
			continue
		sum += Vector2(at.x, at.y)
		count += 1
	if count == 0:
		return {"x": 0.4, "z": 1.1}
	return {"x": sum.x / count, "y": 0.0, "z": sum.y / count}


func _process(_delta: float) -> void:
	if _approach.is_empty():
		return
	for role in _approach:
		if not _role_to_id.has(role):
			continue
		var spec: Dictionary = _approach[role]
		var toward := str(spec.get("toward", ""))
		if not _role_to_id.has(toward):
			continue
		var here: Vector2 = core.live_xz(str(_role_to_id[role]))
		var there: Vector2 = core.live_xz(str(_role_to_id[toward]))
		var dist := here.distance_to(there)
		var feel := _feel_for_distance(spec, dist)
		if feel.is_empty() or str(_feels.get(role, "")) == feel:
			continue
		_feels[role] = feel
		core.set_figure_label(str(_role_to_id[role]), "%s · %s" % [role, feel])


func _feel_for_distance(spec: Dictionary, dist: float) -> String:
	var bands: Array = spec.get("bands", [])
	var chosen := ""
	var gate := -1.0
	for band in bands:
		if typeof(band) != TYPE_DICTIONARY:
			continue
		var min_d := float(band.get("min", 0.0))
		if dist + 0.001 >= min_d and min_d >= gate:
			gate = min_d
			chosen = str(band.get("feel", ""))
	return chosen


func _figure_snap() -> Dictionary:
	if _arm != "S" or _location.begins_with("Вне"):
		return {}
	var out: Dictionary = {}
	for role in _figures:
		var id: String = str(_role_to_id.get(role, ""))
		if id.is_empty():
			continue
		var at := _pose_of(role)
		if is_nan(at.x):
			continue
		var feel := str(_feels.get(role, "")).strip_edges()
		var title := str(role)
		if not feel.is_empty():
			title = "%s · %s" % [title, feel]
		out[id] = {
			"x": at.x, "z": at.y, "yaw": at.z,
			"label": title, "feel": feel,
			"visible": true, "placeable": false, "blocks": true,
		}
	return out


func _pose_of(role: String) -> Vector3:
	var raw: Variant = _figures.get(role)
	if raw is Dictionary:
		var at := Vector2(float(raw.get("x", 0.0)), float(raw.get("z", 0.0)))
		var yaw := float(raw.get("yaw", 0.0))
		if raw.has("look"):
			var other := str(raw.get("look"))
			var there := _point_of(other)
			if not is_nan(there.x):
				var delta := there - at
				yaw = rad_to_deg(atan2(delta.x, delta.y))
		return Vector3(at.x, at.y, yaw)
	var place := str(raw)
	if not PLACES.has(place):
		return Vector3(NAN, NAN, 0.0)
	var named: Vector2 = PLACES[place]
	return Vector3(named.x, named.y, 0.0)


func _point_of(role: String) -> Vector2:
	var raw: Variant = _figures.get(role)
	if raw is Dictionary:
		return Vector2(float(raw.get("x", 0.0)), float(raw.get("z", 0.0)))
	var place := str(raw)
	if PLACES.has(place):
		return PLACES[place]
	return Vector2(NAN, NAN)