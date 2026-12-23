extends SceneTree

const PF2_SPATIAL = preload("res://playback/spatial.gd")
const PF2_TIMING = preload("res://playback/timing.gd")
const FIGURE_ROLES = ["mother", "self", "brother"]

var _exit_code := 0


func _initialize() -> void:
	call_deferred("run")


func session_path() -> String:
	var file := "res://session.json"
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--session="):
			file = arg.trim_prefix("--session=")
	return file


func spatial_arg() -> String:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--spatial="):
			return arg.trim_prefix("--spatial=")
	return ""


func fail(msg: String, code: int = 5) -> void:
	if _exit_code == 0:
		_exit_code = code
	push_error(msg)


func check_steps(sim, branch: String, index: int) -> void:
	if _exit_code != 0:
		return
	if sim.step_id() != index:
		fail("Ветка %s: на шаге %d получен step_id %d" % [branch, index + 1, sim.step_id() + 1])
	var frame = sim.frames[branch][index]
	var spat = sim.spatial_frames[branch][index] if sim.spatial_active else null
	for k in range(3):
		var pose = frame.poses[k]
		var root3: Node3D = sim.people[k].root
		var path_actor := -1
		var op := "noop"
		if spat != null:
			path_actor = spat.actor if typeof(spat.actor) == TYPE_INT else FIGURE_ROLES.find(str(spat.actor))
			op = spat.action.get("op", "noop")
		if spat != null and path_actor == k and spat.path.size() > 0:
			if op == "move":
				var end_path = spat.path[spat.path.size() - 1]
				var pos := root3.position
				if Vector2(pos.x, pos.z).distance_to(Vector2(end_path[0], end_path[1])) > 0.18:
					fail("Ветка %s шаг %d: путь фигуры %d" % [branch, index + 1, k + 1])
			if sim.states[k] != pose[3]:
				fail("Ветка %s шаг %d: состояние фигуры %d" % [branch, index + 1, k + 1])
			continue
		var pos := Vector3(float(pose[0]), 0.0, float(pose[1]))
		if root3.position.distance_to(pos) > 0.001:
			fail("Ветка %s шаг %d: позиция фигуры %d" % [branch, index + 1, k + 1])
		if absf(angle_difference(root3.rotation.y, deg_to_rad(float(pose[2])))) > 0.001:
			fail("Ветка %s шаг %d: поворот фигуры %d" % [branch, index + 1, k + 1])
		if sim.states[k] != pose[3]:
			fail("Ветка %s шаг %d: состояние фигуры %d" % [branch, index + 1, k + 1])
	check_objects(sim, branch, index)


func check_objects(sim, branch: String, index: int) -> void:
	if _exit_code != 0:
		return
	if not sim.spatial_active:
		for p in sim.props:
			if p.visible:
				fail("v1: предметы не должны отображаться в записи")
		return
	var snap = sim.spatial_frames[branch][index]
	for o in snap.objects:
		if o.held_by != null:
			continue
		if snap.action.op == "put" and o.id == snap.action.object_id:
			continue
		var idx = PF2_SPATIAL.OBJ_IDS[o.id]
		var prop = sim.props[idx]
		if not prop.visible:
			fail("Ветка %s шаг %d: скрыт предмет %s" % [branch, index + 1, o.id])
		var want = Vector3(o.xyz[0], o.xyz[1], o.xyz[2])
		var flat := Vector2(prop.position.x, prop.position.z).distance_to(Vector2(want.x, want.z))
		var tol := 0.12 if snap.action.op == "put" else 0.04
		if flat > tol or absf(prop.position.y - want.y) > 0.18:
			fail("Ветка %s шаг %d: предмет %s" % [branch, index + 1, o.id])


func settle_step(sim, branch: String, index: int) -> void:
	if _exit_code != 0:
		return
	sim.action(branch)
	sim.jump(index)
	sim.update_scene(0.0)
	if not sim.spatial_active:
		check_steps(sim, branch, index)
	sim.seek(index * PF2_TIMING.BEAT + PF2_TIMING.BEAT - 0.05)
	sim.update_scene(0.0)
	await process_frame
	sim.update_scene(0.0)
	check_steps(sim, branch, index)


func run() -> void:
	var path := session_path()
	if not FileAccess.file_exists(path):
		fail("Нет session: " + path, 2)
		return
	var data = JSON.parse_string(FileAccess.get_file_as_string(path))
	if data == null:
		fail("Неверный JSON: " + path, 2)
		return

	var sim = load("res://room.tscn").instantiate()
	if spatial_arg() != "":
		sim.spatial_path = spatial_arg()
	root.add_child(sim)
	sim.set_process(false)
	await process_frame
	await process_frame
	if sim.file_error != "":
		fail(sim.file_error, 3)
		return

	var ticks: int = sim.frames.A.size()
	var total: int = ticks * 2
	var mid: int = ticks / 2

	sim.set_mode(false)
	sim.selected = -1

	sim.action("A")
	settle_step(sim, "A", ticks - 1)
	settle_step(sim, "A", 0)
	settle_step(sim, "A", mid)

	sim.action("B")
	settle_step(sim, "B", 0)

	var checked := 0
	for branch in ["A", "B"]:
		for i in range(ticks):
			settle_step(sim, branch, i)
			checked += 1
			if _exit_code != 0:
				break
		if _exit_code != 0:
			break

	if _exit_code != 0:
		quit(_exit_code)
		return

	if checked != total:
		fail("Счётчик кадров %d, ожидалось %d" % [checked, total])
		quit(_exit_code)
		return

	var saved_sec = sim.seconds
	var saved_branch = sim.branch
	sim.set_mode(true)
	sim.update_scene(0.0)
	sim.set_mode(false)
	if sim.seconds != saved_sec or sim.branch != saved_branch:
		fail("Студия изменила время или ветку воспроизведения")

	var before: float = sim.seconds
	sim.action("A")
	if sim.seconds != before:
		fail("Переключение A не должно менять время")
	sim.action("camera")
	if sim.pitch < 1.3:
		fail("Вид сверху не активировался")

	if _exit_code != 0:
		quit(_exit_code)
		return

	print("PF2 REPLAY OK ", total)
	quit(0)