extends SceneTree
## Saves studio frame to --out= for visual regression (needs display or xvfb).

func _initialize() -> void:
    call_deferred("run")


func run() -> void:
    var out_path := ""
    for arg in OS.get_cmdline_user_args():
        if arg.begins_with("--out="):
            out_path = arg.trim_prefix("--out=")
    if out_path == "":
        fail("missing --out=", 2)
        return
    var sim = load("res://room.tscn").instantiate()
    root.add_child(sim)
    sim.set_process(false)
    await process_frame
    await process_frame
    if sim.file_error != "":
        fail(sim.file_error, 3)
        return
    sim.set_mode(true)
    sim.selected = 1
    sim.yaw = 0.35
    sim.pitch = 0.62
    sim.zoom = 1.0
    for _i in range(30):
        sim.update_scene(0.033)
    await process_frame
    await RenderingServer.frame_post_draw
    var tex = root.get_texture()
    if tex == null:
        fail("no root texture", 4)
        return
    var im = tex.get_image()
    if im == null or im.is_empty():
        fail("empty image", 5)
        return
    var err = im.save_png(out_path)
    if err != OK:
        fail("save_png failed", 6)
        return
    var mean := _luma_stats(im)
    if mean.wall_body_delta < 12.0:
        fail("low wall/body contrast %.1f" % mean.wall_body_delta, 7)
        return
    print("RENDER OK ", out_path, " contrast=", mean.wall_body_delta)
    quit(0)


func fail(msg: String, code: int) -> void:
    push_error(msg)
    quit(code)


func _luma_stats(im: Image) -> Dictionary:
    var wall := 0.0
    var body := 0.0
    var wn := 0
    var bn := 0
    var w := im.get_width()
    var h := im.get_height()
    for y in range(h):
        for x in range(w):
            var c = im.get_pixel(x, y)
            var ylum = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b
            if x < int(w * 0.12) and y > int(h * 0.2) and y < int(h * 0.85):
                wall += ylum
                wn += 1
            if x > int(w * 0.42) and x < int(w * 0.58) and y > int(h * 0.28) and y < int(h * 0.72):
                body += ylum
                bn += 1
    var wa = wall / maxf(1, wn)
    var ba = body / maxf(1, bn)
    return {"wall_body_delta": absf(wa - ba) * 255.0}