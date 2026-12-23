extends "res://stage.gd"
## PF4 «case» viewport: белая комната, три фигуры, изолированные ветки C/A/B, орбита камеры.

const TIMING := preload("res://playback/timing.gd")
const MOOD_STYLE := preload("res://visual/mood_style.gd")
const CONTRACT := preload("res://pf4_room/case_contract.gd")
const DIVERGENCE := preload("res://pf4_room/case_divergence.gd")

signal context_changed(payload: Dictionary)
signal step_changed(step: int, frame_from: int, frame_to: int)
signal arm_changed(arm: String)
signal divergence_updated(first_step: int, criterion: String, has_divergence: bool)
signal playback_changed(playing: bool, seconds: float, speed: float)
signal figure_focused(index: int, role_name: String, mood: String)
signal together_changed(enabled: bool, left_arm: String, right_arm: String)
signal hud_visibility_changed(visible: bool)
signal load_failed(reason: String)

var camera_main := Camera3D.new()
var camera_together := Camera3D.new()
var hud := preload("res://pf4_room/case_hud.gd").new()

var session_path := ""
var session_meta := {}
var frames := {}
var arms: Array[String] = ["C", "A", "B"]
var names: Array[String] = []
var branch := "A"
var seconds := 0.0
var speed := 1.0
var playing := false
var selected := -1
var figure_moods: Array[String] = ["ожидание", "ожидание", "ожидание"]
var divergence_step := -1
var divergence_criterion := "action"
var together := false
var together_left := "A"
var together_right := "B"
var hud_visible := true

var experiment_id := ""
var case_seed := 0
var origin_label := "fixture"

var yaw := 0.155
var pitch := 0.54
var zoom := 1.0
var orbit_drag := false
var scrubbing := false
var embedded := false
var _ring_materials: Array[StandardMaterial3D] = []
var clock := 0.0
var tags: Array = []
var file_error := ""
var scene_roles: Array = []
var scene_kind := ""
var agreement_place := ""
var agreement_table: Node3D
var story_sets: Dictionary = {}

var _viewport_w := 1440
var _viewport_h := 900


func _ready() -> void:
	build_space()
	if embedded:
		people[3].root.position = Vector3(-2.2, 0, 2.45)
		people[3].root.rotation.y = 1.77
		people[4].root.position = Vector3(2.2, 0, 2.45)
		people[4].root.rotation.y = -1.77
		for child in ground.get_children().slice(1):
			child.hide() # the case room is matte and undecorated
		for wall in walls:
			for child in wall.get_children():
				if child is MeshInstance3D:
					child.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for swatch in [[FLOOR, "bac5d4"], [WALL, "dce4ef"], [WHITE, "ced8e5"]]:
			var material: StandardMaterial3D = mats.get(str(swatch[0]) + "false")
			if material != null:
				material.albedo_color = Color(swatch[1])
		var direct_energy := 0.55
		for child in get_children():
			if child is DirectionalLight3D:
				child.light_energy = direct_energy
				child.directional_shadow_max_distance = 23.0
				child.shadow_bias = 0.16
				direct_energy = 0.13
			elif child is WorldEnvironment:
				child.environment.ambient_light_energy = 0.32
				child.environment.background_color = Color("#cfd8e5")
	for child in ring.get_children():
		var mesh := child as MeshInstance3D
		if mesh != null and mesh.material_override != null:
			if _ring_materials.is_empty():
				_ring_materials.append(mesh.material_override.duplicate() as StandardMaterial3D)
			mesh.material_override = _ring_materials[0]
	add_child(camera_main)
	camera_main.current = true
	camera_main.projection = Camera3D.PROJECTION_ORTHOGONAL
	add_child(camera_together)
	camera_together.current = false
	camera_together.projection = Camera3D.PROJECTION_ORTHOGONAL
	var layer := CanvasLayer.new()
	layer.layer = 10
	add_child(layer)
	layer.add_child(hud)
	hud.size = Vector2(_viewport_w, _viewport_h)
	hud.mouse_filter = Control.MOUSE_FILTER_IGNORE
	hud.room = self
	if embedded:
		set_hud_visible(false)
		set_process_unhandled_input(false)
	for i in range(2):
		props[i].visible = false
	agreement_table = node(self)
	agreement_table.position = Vector3(0, 0, -.38)
	box(agreement_table, 0, .56, 0, 1.18, .10, .72, "dce4ef")
	box(agreement_table, 0, .25, 0, .32, .52, .33, "ced8e5")
	agreement_table.hide()
	_build_story_sets()
	set_process(false)
	_emit_context()


func configure_viewport(width: int, height: int) -> void:
	_viewport_w = width
	_viewport_h = height
	hud.size = Vector2(width, height)


func load_session(path: String) -> bool:
	session_path = path
	return load_record(CONTRACT.load_json(path))


func load_record(raw: Variant, paired_frames := false) -> bool:
	file_error = ""
	var v: Dictionary = CONTRACT.validate_session(raw)
	if not v.ok or (paired_frames and int(v.steps) % 2 != 0):
		file_error = "PF4 case: %s" % (v.reason if not v.ok else "неполная пара кадров")
		load_failed.emit(file_error)
		return false
	var data: Dictionary = CONTRACT.ensure_control_branch(raw)
	session_meta = {
		"seed": int(data.get("seed", 0)),
		"control_synthetic": bool(data.get("_control_synthetic", false)),
	}
	case_seed = session_meta.seed
	frames = data.branches
	if paired_frames:
		for arm in frames:
			var source: Array = frames[arm]
			var responses: Array = []
			for i in range(0, source.size(), 2):
				var response: Dictionary = source[i + 1]
				response["event_pose"] = source[i].poses
				response["event_speaker"] = source[i].speaker
				if source[i].has("staging"):
					response["event_staging"] = source[i].staging
				elif source[i].has("scene_type"):
					response["event_staging"] = _story_staging(source[i])
				responses.append(response)
			frames[arm] = responses
	arms = v.arms
	if not arms.has("C"):
		arms = ["C", "A", "B"]
	names = v.roles
	_recompute_divergence()
	branch = "A" if arms.has("A") else str(arms[0])
	seconds = 0.0
	playing = false
	selected = -1
	snap_to_step(0)
	set_process(true)
	_emit_context()
	return true


func load_from_index(run_root: String, index_path: String, experiment_id_wanted: String, seed_wanted: int = -1) -> bool:
	var idx: Variant = CONTRACT.load_json(index_path)
	var header: Dictionary = CONTRACT.parse_index_header(idx)
	if not header.ok:
		file_error = header.reason
		load_failed.emit(file_error)
		return false
	experiment_id = experiment_id_wanted
	for exp in header.experiments:
		if str(exp.get("id", "")) != experiment_id_wanted:
			continue
		origin_label = str(exp.get("origin", "reference"))
		var seeds: Array = exp.get("seeds", [])
		var art: Dictionary = exp.get("artifacts", {})
		var scene_rel := ""
		if seed_wanted >= 0:
			for ep in exp.get("episodes", []):
				if int(ep.get("seed", -1)) == seed_wanted and ep.get("scene_ref") is String:
					scene_rel = ep.scene_ref
					case_seed = seed_wanted
					break
		if scene_rel == "" and art.get("session") is String:
			scene_rel = art.session
		if scene_rel == "" and seeds.size() > 0:
			scene_rel = "reference/scene-%d.json" % int(seeds[0])
		var full := CONTRACT.resolve_scene_ref(run_root, scene_rel)
		if full == "" or not FileAccess.file_exists(full):
			file_error = "нет scene_ref: %s" % scene_rel
			load_failed.emit(file_error)
			return false
		return load_session(full)
	file_error = "эксперимент не найден: %s" % experiment_id_wanted
	load_failed.emit(file_error)
	return false


func set_experiment_context(exp_id: String, origin: String, seed: int) -> void:
	experiment_id = exp_id
	origin_label = origin
	case_seed = seed
	_emit_context()


func set_divergence_criterion(criterion: String) -> void:
	if criterion not in DIVERGENCE.CRITERIA:
		return
	divergence_criterion = criterion
	_recompute_divergence()


func set_arm(arm: String) -> void:
	if not arms.has(arm):
		return
	var step := step_index()
	branch = arm
	snap_to_step(step)
	arm_changed.emit(arm)
	_emit_step(step)


func snap_to_step(step: int) -> void:
	playing = false
	var beat := TIMING.BEAT
	seconds = float(clampi(step, 0, _step_count() - 1)) * beat + beat - 0.05
	update_scene(0.0)


func set_step(step: int) -> void:
	snap_to_step(step)


func seek_seconds(t: float) -> void:
	playing = false
	seconds = clampf(t, 0.0, float(_step_count()) * TIMING.BEAT)


func step_index() -> int:
	return mini(floori(seconds / TIMING.BEAT), _step_count() - 1)


func jump_step(delta: int) -> void:
	var target := clampi(step_index() + delta, 0, _step_count() - 1)
	snap_to_step(target)
	_emit_step(target)


func jump_first_divergence() -> void:
	if divergence_step >= 0:
		snap_to_step(divergence_step)


func toggle_playback() -> void:
	if seconds >= float(_step_count()) * TIMING.BEAT:
		seconds = 0.0
	playing = not playing
	playback_changed.emit(playing, seconds, speed)


func cycle_speed() -> void:
	speed = {1.0: 2.0, 2.0: 0.5, 0.5: 1.0}.get(speed, 1.0)
	playback_changed.emit(playing, seconds, speed)


func set_together(enabled: bool, left_arm := "A", right_arm := "B") -> void:
	together = enabled
	together_left = left_arm
	together_right = right_arm
	# Dual SubViewport wiring is owned by dashboard; we only expose arms + step lock.
	together_changed.emit(enabled, left_arm, right_arm)
	_emit_context()


func set_hud_visible(on: bool) -> void:
	hud_visible = on
	hud.visible = on
	hud_visibility_changed.emit(on)


func focus_figure(index: int) -> void:
	if index < 0 or index > 4:
		return
	selected = index
	playing = false
	var mood: String = figure_moods[index] if index < 3 else ""
	figure_focused.emit(index, names[index] if index < names.size() else "", mood)


func capture_metadata(view_id: String = "main") -> Dictionary:
	var step := step_index()
	var span := CONTRACT.frame_span(step + 1)
	return {
		"view": view_id,
		"experiment_id": experiment_id,
		"origin": origin_label,
		"seed": case_seed,
		"arm": branch,
		"step": step + 1,
		"frame_from": span.x,
		"frame_to": span.y,
		"session": session_path,
		"viewport": Vector2i(_viewport_w, _viewport_h),
		"divergence_criterion": divergence_criterion,
		"divergence_step": divergence_step,
	}


func get_dashboard_state() -> Dictionary:
	var step := step_index()
	var line: Dictionary = _frame(branch, step)
	var span := CONTRACT.frame_span(step + 1)
	return {
		"experiment_id": experiment_id,
		"origin": origin_label,
		"seed": case_seed,
		"arms": arms,
		"arm": branch,
		"step": step,
		"steps": _step_count(),
		"frame_from": span.x,
		"frame_to": span.y,
		"playing": playing,
		"seconds": seconds,
		"speed": speed,
		"line": line.get("line", ""),
		"speaker": line.get("speaker", ""),
		"action": line.get("action", null),
		"divergence_step": divergence_step,
		"divergence_criterion": divergence_criterion,
		"together": together,
		"control_synthetic": session_meta.get("control_synthetic", false),
	}


func handle_dashboard_command(cmd: String, args: Dictionary = {}) -> void:
	if cmd.begins_with("arm:"):
		set_arm(cmd.trim_prefix("arm:"))
		return
	match cmd:
		"arm":
			set_arm(str(args.get("arm", "A")))
		"step":
			set_step(int(args.get("step", 0)))
		"seek_event":
			if args.get("frame_from") != null:
				var ff: int = int(args.frame_from)
				set_step(maxi(0, ff / 2))
		"divergence":
			set_divergence_criterion(str(args.get("criterion", "action")))
		"divergence:text":
			set_divergence_criterion("text" if divergence_criterion != "text" else "action")
		"first_divergence":
			jump_first_divergence()
		"prev":
			jump_step(-1)
		"next":
			jump_step(1)
		"play":
			toggle_playback()
		"speed":
			cycle_speed()
		"together":
			if args.is_empty():
				set_together(not together, together_left, together_right)
			else:
				set_together(bool(args.get("enabled", false)), str(args.get("left", "A")), str(args.get("right", "B")))
		"hud":
			set_hud_visible(bool(args.get("visible", true)))
		"camera":
			if pitch > 1.3:
				pitch = 0.54
				yaw = 0.155
			else:
				pitch = 1.535
				yaw = 0.0
			zoom = 1.0
			update_scene(0.0)


func screen_point(world: Vector3) -> Vector2:
	return camera_main.unproject_position(world)


func hud_click(pos: Vector2) -> bool:
	return hud.click(pos)


func _step_count() -> int:
	var a: Array = frames.get("A", [])
	return a.size()


func _frame(arm: String, step: int) -> Dictionary:
	var list: Array = frames.get(arm, [])
	if step < 0 or step >= list.size():
		return {}
	return list[step]


func _recompute_divergence() -> void:
	var compare_arms: Array = arms.duplicate()
	if compare_arms.size() < 2:
		divergence_step = -1
	else:
		divergence_step = DIVERGENCE.first_divergence(frames, compare_arms, divergence_criterion)
	divergence_updated.emit(divergence_step, divergence_criterion, divergence_step >= 0)


func _emit_step(step: int) -> void:
	var span := CONTRACT.frame_span(step + 1)
	step_changed.emit(step, span.x, span.y)
	playback_changed.emit(playing, seconds, speed)


func _emit_context() -> void:
	context_changed.emit(get_dashboard_state())


func _replay_pose(delta: float) -> void:
	if playing:
		seconds = minf(float(_step_count()) * TIMING.BEAT, seconds + delta * speed)
		if seconds >= float(_step_count()) * TIMING.BEAT:
			playing = false
	var n := step_index()
	var f: Dictionary = _frame(branch, n)
	if f.is_empty():
		return
	var local_t := seconds - float(n) * TIMING.BEAT
	var u := TIMING.pose_u(local_t)
	var t := smoothstep(0.0, 1.0, u)
	var staging: Dictionary = f.get("staging", _story_staging(f))
	var incoming: Dictionary = f.get("event_staging", staging)
	scene_roles = staging.get("labels", [])
	scene_kind = str(staging.get("kind", ""))
	var old_place := str(incoming.get("agreement", ""))
	var new_place := str(staging.get("agreement", ""))
	var journal_item := f.has("scene_type")
	var answered := local_t >= TIMING.POSE_BLEND if journal_item else t >= 1.0
	agreement_place = new_place if answered else old_place
	for i in range(5):
		var gait := 0.0
		var bend := 0.0
		var grip := 0.0
		var actor: Node3D = people[i].root
		actor.visible = scene_roles.is_empty() or (i < scene_roles.size() and str(scene_roles[i]) != "")
		if i < 3:
			var a: Array = f.get("event_pose", _frame(branch, maxi(0, n - 1)).poses)[i]
			var b: Array = f.poses[i]
			var p: Node3D = people[i].root
			var start := Vector3(a[0], 0.0, a[1])
			var finish := Vector3(b[0], 0.0, b[1])
			p.position = start.lerp(finish, t)
			p.rotation.y = lerp_angle(deg_to_rad(a[2]), deg_to_rad(b[2]), t)
			gait = sin(u * 4.0 * PI) * minf(1.0, start.distance_to(finish) * 2.0)
			figure_moods[i] = str(b[3])
			var held_here := (i == 1 and agreement_place == "roman") or (i == 0 and agreement_place == "partner")
			if not journal_item:
				held_here = (i == 1 and (old_place == "roman" or new_place == "roman")) \
					or (i == 0 and (old_place == "partner" or new_place == "partner"))
			if held_here:
				grip = 0.7
		var speaker: String = _speaker_at(f)
		var speaking: bool = i < names.size() and names[i] == speaker
		var mood_line: String = figure_moods[i] if i < 3 else ""
		articulate(i, mood_line, gait, bend, grip, speaking, seconds)
	# In the story there is no object before the journal introduces it, and
	# the incoming phase must never reveal the position from the answer.
	var show_agreement := not agreement_place.is_empty() if journal_item else \
		not old_place.is_empty() or not new_place.is_empty()
	agreement_table.visible = show_agreement
	props[0].visible = show_agreement
	if props[0].visible:
		props[0].global_position = _agreement_anchor(agreement_place) if journal_item else \
			_agreement_anchor(old_place).lerp(_agreement_anchor(new_place), t)


func _story_staging(frame: Dictionary) -> Dictionary:
	if not frame.has("scene_type"):
		return {}
	var labels: Array = frame.get("role_labels", []).duplicate()
	var active: Array[int] = []
	for role in frame.get("present_roles", []):
		active.append(int(role))
	for i in range(labels.size()):
		if i not in active:
			labels[i] = ""
	var item: Variant = frame.get("item")
	var place := ""
	if item is Dictionary:
		match item.get("zone"):
			"roman": place = "roman"
			"mother", "colleague": place = "partner"
			"shared": place = "common"
			_: place = "common" if str(item.get("position", "")).begins_with("общая зона") else "unresolved"
	return {"labels": labels, "kind": frame.get("location", frame.scene_type), "agreement": place}


func _build_story_sets() -> void:
	var cabinet: Node3D = node(self)
	box(cabinet, 2.85, .43, -1.35, 1.2, .86, .65, "ced8e5")
	box(cabinet, 2.85, .89, -1.35, 1.28, .06, .70, "dce4ef")
	box(cabinet, 2.85, .55, -1.02, .45, .05, .025, "a9b5c5")
	var home: Node3D = node(self)
	box(home, -2.6, .36, -1.27, 1.55, .50, .58, "dce4ef")
	box(home, -2.6, .65, -1.27, 1.58, .08, .62, "ced8e5")
	var work: Node3D = node(self)
	box(work, -2.45, .92, -1.45, 1.65, .10, .65, "dce4ef")
	for x in [-3.16, -1.74]:
		box(work, x, .45, -1.45, .10, .90, .60, "c4cfdf")
	box(work, -2.78, 1.04, -1.45, .41, .14, .40, "a9b5c5")
	story_sets = {"Кабинет": cabinet, "Дом": home, "Работа": work}
	for set_piece in story_sets.values():
		set_piece.hide()


func _agreement_anchor(place: String) -> Vector3:
	match place:
		"roman", "partner":
			var owner := 1 if place == "roman" else 0
			var hand: Node3D = people[owner].limbs[1][5]
			return hand.global_position + Vector3(0, .05, .06)
		"common":
			return Vector3(0, .83, -.38)
		_:
			return Vector3(.35, .83, -.32)


func display_role(index: int) -> String:
	if not scene_roles.is_empty():
		return str(scene_roles[index]) if index < scene_roles.size() else ""
	return names[index] if index < names.size() else "Наблюдатель %d" % (index - 2)


func _speaker_at(line: Dictionary) -> String:
	var local_t := seconds - float(step_index()) * TIMING.BEAT
	if line.has("event_speaker") and local_t < TIMING.POSE_BLEND:
		return str(line.event_speaker)
	return "" if line.get("line", "") == "" else str(line.get("speaker", ""))


func _update_cameras() -> void:
	var center := Vector3(0.0, 0.82, 0.0)
	var size_main := (8.25 + 3.2 * (pitch - 0.54)) / zoom
	if embedded:
		camera_main.keep_aspect = Camera3D.KEEP_WIDTH
		var aspect := float(_viewport_w) / maxf(float(_viewport_h), 1.0)
		size_main = maxf(8.15, 5.65 * aspect) / zoom
		if not scene_kind.is_empty():
			size_main = maxf(7.0, 4.7 * aspect) / zoom
		if pitch > 1.3:
			size_main = maxf(size_main, 7.3 * aspect)
	camera_main.size = size_main
	camera_main.position = center + Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)) * 18.0
	camera_main.look_at(center)
	if together:
		camera_together.size = size_main * 0.92
		camera_together.position = camera_main.position + Vector3(0.35, 0.0, -0.2)
		camera_together.look_at(center + Vector3(0.15, 0.0, 0.0))


func _update_labels(active: int) -> void:
	tags.clear()
	var used: Array = []
	for p in people:
		var anchor := screen_point(p.head.global_position + Vector3.UP * 0.15)
		var foot := screen_point(p.root.global_position)
		used.append(Rect2(anchor - Vector2(24, 27), Vector2(48, 54)).expand(foot + Vector2(24, 5)).expand(foot - Vector2(24, 5)))
	for i in range(5):
		var xy := screen_point(people[i].head.global_position + Vector3.UP * 0.15)
		var label: String = names[i] if i < 3 else ["Клиент", "Психолог"][i - 3]
		var w := clampf(24.0 + label.length() * 11.0, 52.0, 224.0)
		var at := xy - Vector2(w * 0.5, 66.0)
		var r := Rect2(at, Vector2(w, 30.0))
		for j in range(26):
			var offset := Vector2(0.0, -j * 34.0) if j < 4 else Vector2(
				(1.0 if j % 2 == 0 else -1.0) * (w + 5.0) * (1.0 + floori((j - 4) / 8.0)),
				((j - 4) % 8) * 17.0 - 34.0
			)
			r.position = (at + offset).clamp(Vector2(15.0, 100.0), Vector2(float(_viewport_w) - w - 16.0, float(_viewport_h) - 110.0))
			var free := true
			for other in used:
				if other.intersects(r.grow(3.0)):
					free = false
					break
			if free:
				break
		used.append(r)
		var mood_label: String = figure_moods[i] if i < 3 else ""
		tags.append([r, xy, label, i == active, i == selected, mood_label])


func _process(delta: float) -> void:
	update_scene(minf(delta, 0.05))


func update_scene(delta: float) -> void:
	clock += delta
	_replay_pose(delta)
	_update_cameras()
	for i in range(4):
		walls[i].visible = cos(yaw - i * PI / 2.0) > 0.12 and pitch < 1.38
	for location in story_sets:
		story_sets[location].visible = scene_kind == location
	var line: Dictionary = _frame(branch, step_index())
	var active := selected
	if active < 0 and line.has("speaker"):
		active = names.find(_speaker_at(line))
	ring.visible = active >= 0 and active < 3 and people[active].root.visible
	if active >= 0 and active < 3:
		ring.position = people[active].root.position
		var col := Color(MOOD_STYLE.ring(MOOD_STYLE.normalize(figure_moods[active])))
		for mat in _ring_materials:
			mat.albedo_color = col
	if not embedded:
		_update_labels(active)
	if hud_visible:
		hud.queue_redraw()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_H:
				set_hud_visible(not hud_visible)
			KEY_SPACE:
				toggle_playback()
			KEY_LEFT:
				jump_step(-1)
			KEY_RIGHT:
				jump_step(1)
			KEY_A:
				set_arm("A")
			KEY_B:
				set_arm("B")
			KEY_C:
				set_arm("C")
			KEY_D:
				jump_first_divergence()
			KEY_T:
				handle_dashboard_command("camera")
	if event is InputEventMouseButton:
		if event.button_index in [MOUSE_BUTTON_RIGHT, MOUSE_BUTTON_MIDDLE]:
			orbit_drag = event.pressed
		if event.button_index == MOUSE_BUTTON_LEFT and event.pressed:
			_pick(event.position)
		if event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
			zoom = minf(1.85, zoom * 1.09)
		if event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			zoom = maxf(0.65, zoom / 1.09)
	if event is InputEventMouseMotion and orbit_drag:
		yaw -= event.relative.x * 0.008
		pitch = clampf(pitch + event.relative.y * 0.006, 0.22, 1.55)


func _pick(pos: Vector2) -> void:
	if hud_click(pos):
		return
	for i in range(tags.size()):
		if tags[i][0].has_point(pos):
			focus_figure(i)
			return