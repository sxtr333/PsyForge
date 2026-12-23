extends SceneTree
## PNG capture for PF4 case room (metadata on stdout).
##   godot --path PsyForgeWhite --headless -s res://pf4_room/capture_pf4_room.gd -- \
##     --session=... --out=/tmp/pf4.png --arm=B --step=3 --width=1152 --height=720

const ROOM := preload("res://pf4_room/case_room.gd")


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var session := "res://pf4_room/fixtures/triple_step.json"
	var out_path := "user://pf4_room_capture.png"
	var arm := ""
	var step := -1
	var width := 1152
	var height := 720
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--session="):
			session = arg.trim_prefix("--session=")
		elif arg.begins_with("--out="):
			out_path = arg.trim_prefix("--out=")
		elif arg.begins_with("--arm="):
			arm = arg.trim_prefix("--arm=")
		elif arg.begins_with("--step="):
			step = int(arg.trim_prefix("--step="))
		elif arg.begins_with("--width="):
			width = int(arg.trim_prefix("--width="))
		elif arg.begins_with("--height="):
			height = int(arg.trim_prefix("--height="))
	var room = ROOM.new()
	root.add_child(room)
	room.configure_viewport(width, height)
	get_root().size = Vector2i(width, height)
	await process_frame
	if not room.load_session(session):
		push_error(room.file_error)
		quit(2)
	if arm != "":
		room.set_arm(arm)
	if step >= 0:
		room.snap_to_step(step)
	await create_timer(0.35).timeout
	room.update_scene(0.0)
	await process_frame
	var img := root.get_viewport().get_texture().get_image()
	var err := img.save_png(out_path)
	if err != OK:
		push_error("save_png %s" % err)
		quit(3)
	var meta := room.capture_metadata("capture")
	meta["path"] = out_path
	print("PF4_CAPTURE ", JSON.stringify(meta))
	quit(0)