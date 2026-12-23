extends SceneTree
## Headless PF4 room checks. No network, no Ollama.
##   godot --path PsyForgeWhite --headless -s res://pf4_room/test_pf4_room.gd

const CONTRACT := preload("res://pf4_room/case_contract.gd")
const ROOM := preload("res://pf4_room/case_room.gd")


func _initialize() -> void:
	call_deferred("_run")


func _fail(msg: String) -> void:
	push_error(msg)
	quit(1)


func _assert(cond: bool, msg: String) -> void:
	if not cond:
		_fail(msg)


func _run() -> void:
	var room = ROOM.new()
	root.add_child(room)
	await process_frame
	await process_frame
	var fixture := "res://pf4_room/fixtures/triple_step.json"
	_assert(room.load_session(fixture), "fixture load")
	_assert(room.arms.size() == 3, "arms C/A/B")
	_assert(room.divergence_step == 1, "action divergence step 1")
	room.set_divergence_criterion("text")
	_assert(room.divergence_step == 1, "text divergence step 1")
	room.snap_to_step(1)
	var step1 := room.step_index()
	room.set_arm("B")
	_assert(room.step_index() == step1, "branch keeps step")
	var p_b: Vector3 = room.people[1].root.position
	room.set_arm("A")
	var p_a: Vector3 = room.people[1].root.position
	_assert(p_a.distance_to(p_b) > 0.01, "B pose differs from A at step 1")
	for arm in ["C", "A", "B"]:
		room.set_arm(arm)
		room.snap_to_step(1)
		room.update_scene(0.0)
		var poses: Array = room.frames[arm][1].poses
		for k in range(3):
			var want := Vector3(poses[k][0], 0.0, poses[k][1])
			_assert(room.people[k].root.position.distance_to(want) < 0.02, "pose arm %s fig %d" % [arm, k])
	var span := CONTRACT.frame_span(2)
	_assert(span.x == 2 and span.y == 3, "frame span step 2")
	var meta := room.capture_metadata("test")
	_assert(meta.frame_from == 2, "meta frame_from")
	room.set_experiment_context("local-pilot", "fixture", 47001)
	var dash := room.get_dashboard_state()
	_assert(dash.seed == 47001, "dashboard seed")
	print("PF4_ROOM_OK divergence=", room.divergence_step, " steps=", room._step_count())
	quit(0)