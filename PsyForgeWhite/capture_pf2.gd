extends SceneTree
# Diagnostic only. Uses a real viewport. Never substitute a headless pass for a screenshot.
var s
var out = ""
var label = ""
var spatial_path = ""


func _initialize():
	call_deferred("start")


func snap(mode):
	s.update_scene(0.0)
	await process_frame
	await process_frame
	await RenderingServer.frame_post_draw
	var im = root.get_texture().get_image()
	var file = out.path_join(label + "-" + mode + ".png")
	if im == null or im.is_empty() or FileAccess.file_exists(file):
		return false
	return im.save_png(file) == OK


func start():
	if DisplayServer.get_name() == "headless":
		printerr("Viewport requires a display")
		quit(2)
		return
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--capture-dir="):
			out = a.trim_prefix("--capture-dir=")
		if a.begins_with("--label="):
			label = a.trim_prefix("--label=")
		if a.begins_with("--spatial="):
			spatial_path = a.trim_prefix("--spatial=")
	if not out.is_absolute_path() or label not in ["1152x720", "1920x1080"]:
		quit(2)
		return
	s = load("res://room.tscn").instantiate()
	if spatial_path != "":
		s.spatial_path = spatial_path
	root.add_child(s)
	s.set_process(false)
	await process_frame
	await process_frame
	if s.file_error != "":
		printerr(s.file_error)
		quit(2)
		return
	print("Requested ", label, " window ", DisplayServer.window_get_size())
	s.set_mode(true)
	s.command(Vector3.ZERO, 0)
	for i in range(90):
		s.update_scene(0.033)
	if not (await snap("studio")):
		quit(3)
		return
	s.set_mode(false)
	s.action("diff")
	for mode in ["A", "B"]:
		s.action(mode)
		s.focus(1)
		for i in range(30):
			s.update_scene(0.033)
		if not (await snap(mode)):
			quit(3)
			return
	if spatial_path != "":
		s.branch = "A"
		s.jump(5)
		s.seek(5.0 * 5.0 - 0.05)
		for i in range(40):
			s.update_scene(0.033)
		if not (await snap("v2-put")):
			quit(3)
			return
	s.action("camera")
	for i in range(20):
		s.update_scene(0.033)
	if not (await snap("top")):
		quit(3)
		return
	print("PF2 CAPTURE OK")
	quit()